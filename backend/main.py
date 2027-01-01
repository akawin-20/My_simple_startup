import csv
import hashlib
import hmac
import io
import json
import logging
import os
import secrets
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from typing import Any, Literal, cast
from uuid import UUID

import httpx
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from postgrest.exceptions import APIError
from pydantic import BaseModel, ConfigDict, Field
from supabase import create_client

load_dotenv()
logger = logging.getLogger("autowork")
TZ = timezone(timedelta(hours=7))  # เวลาไทย
MAX_UPLOAD = 10 * 1024 * 1024
MAX_CSV_ROWS = 10_000
PRIORITY = {"urgent": 0, "high": 1, "medium": 2, "normal": 3}

# In-memory sliding-window rate limiter (production แบบหลาย worker ควรย้ายไป Redis/Upstash)
_rate_buckets: dict[str, list[float]] = defaultdict(list)


def check_rate_limit(key: str, limit: int, window_sec: int) -> None:
    now = time.monotonic()
    cutoff = now - window_sec
    hits = [t for t in _rate_buckets[key] if t > cutoff]
    if len(hits) >= limit:
        raise HTTPException(429, "too many requests, please try again later")
    hits.append(now)
    _rate_buckets[key] = hits


app = FastAPI(title="AutoWork API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_ORIGIN", "http://localhost:3000")],
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Summary-Password"],
)


@app.exception_handler(APIError)
def db_error(_, exc: APIError):
    logger.error("DB error: %s", getattr(exc, "code", "unknown"))
    return JSONResponse({"detail": "database error"}, status_code=400)


# ---------- helpers ----------
@lru_cache
def db():
    service_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or os.environ["SUPABASE_SERVICE_KEY"]
    return create_client(os.environ["SUPABASE_URL"], service_key)


def current_user(authorization: str = Header("")) -> str:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() == "bearer" and token:
        try:
            res = db().auth.get_user(token)
            if res and res.user:
                return res.user.id
        except Exception:
            pass
    raise HTTPException(401, "invalid or missing token")


def fetch_all(table: str, owner: str, order: str = "created_at") -> list[dict[str, Any]]:
    # Supabase คืนสูงสุด 1000 แถวต่อครั้ง จึงต้องวนดึง
    rows: list[dict[str, Any]] = []
    while True:
        page = cast(
            list[dict[str, Any]],
            db().table(table).select("*").eq("owner_id", owner).order(order).order("id")
            .range(len(rows), len(rows) + 999).execute().data,
        )
        rows += page
        if len(page) < 1000:
            return rows


def one(query) -> dict[str, Any]:
    rows = cast(list[dict[str, Any]], query.execute().data)
    if not rows:
        raise HTTPException(404, "not found")
    return rows[0]


def own(table: str, row_id: UUID, owner: str) -> dict[str, Any]:
    return one(db().table(table).select("*").eq("id", str(row_id)).eq("owner_id", owner))


def clean(summary: dict) -> dict:
    return {k: v for k, v in summary.items() if k != "password_hash"}


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return f"{salt}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    return hmac.compare_digest(hash_password(password, stored.split("$")[0]), stored)


def messages_of(summary_id: str):
    return db().table("messages").select("*").eq("summary_id", summary_id).order("created_at").execute().data


def add_message(summary_id: str, sender: str, text: str):
    row = {"summary_id": summary_id, "sender": sender, "message": text}
    return db().table("messages").insert(row).execute().data[0]


# ---------- models ----------
class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SummaryFields(Body):
    client_name: str = ""
    scope: str = ""
    total_amount: float = Field(0, ge=0, le=1e10, allow_inf_nan=False)
    due_date: date | None = None
    terms: str = ""
    expires_at: datetime | None = None


class SummaryDraftOut(Body):
    title: str = ""
    client_name: str = ""
    scope: str = ""
    total_amount: float = Field(0, ge=0, le=1e10, allow_inf_nan=False)
    due_date: date | None = None
    terms: str = ""


class SummaryIn(SummaryFields):
    title: str = Field(min_length=1)
    password: str | None = Field(None, min_length=4)


class SummaryPatch(SummaryFields):
    title: str = Field("", min_length=1)
    # approved ตั้งได้จากปุ่มอนุมัติของลูกค้าเท่านั้น
    status: Literal["draft", "sent", "revision"] = "draft"


class MessageIn(Body):
    message: str = Field(min_length=1, max_length=4000)


class RevisionIn(Body):
    note: str = Field(min_length=1, max_length=4000)


class PolishIn(Body):
    note: str = Field(min_length=1, max_length=8000)


class TaskIn(Body):
    title: str = Field(min_length=1)
    due_at: datetime | None = None
    day_slot: date | None = None
    status: Literal["todo", "doing", "done"] = "todo"
    priority: Literal["urgent", "high", "medium", "normal"] = "normal"


class TaskPatch(Body):
    day_slot: date | None = None
    status: Literal["todo", "doing", "done"] = "todo"
    priority: Literal["urgent", "high", "medium", "normal"] = "normal"


api = APIRouter(prefix="/api")


# ---------- dashboard ----------
def month_of(d: date, back: int = 0) -> str:
    y, m = divmod(d.year * 12 + d.month - 1 - back, 12)
    return f"{y}-{m + 1:02d}"


def total(rows, kind: str, month: str = "") -> float:
    return round(sum(float(r["amount"]) for r in rows if r["type"] == kind and r["date"].startswith(month)), 2)


@api.get("/dashboard")
def dashboard(user: str = Depends(current_user)):
    summaries = fetch_all("summaries", user)
    tasks = [t for t in fetch_all("tasks", user) if t["status"] != "done"]
    tx = fetch_all("transactions", user)
    pending = [s for s in summaries if s["status"] in ("sent", "revision")]
    today = datetime.now(TZ).date()
    income = total(tx, "income", month_of(today))
    last = total(tx, "income", month_of(today, 1))
    return {
        "urgent_tasks_count": sum(t["priority"] == "urgent" for t in tasks),
        "pending_deals_count": len(pending),
        "pending_deals_amount": sum(float(s["total_amount"]) for s in pending),
        "monthly_income": income,
        "income_change_pct": round((income - last) / last * 100) if last else 0,
        "recent_summaries": [clean(s) for s in summaries[::-1][:5]],
        "upcoming_tasks": sorted(tasks, key=lambda t: t["due_at"] or "9999")[:5],
    }


# ---------- summaries (เจ้าของ) ----------
@api.get("/summaries")
def list_summaries(user: str = Depends(current_user)):
    return [clean(s) for s in fetch_all("summaries", user)[::-1]]


@api.post("/summaries", status_code=201)
def create_summary(body: SummaryIn, user: str = Depends(current_user)):
    row = body.model_dump(mode="json", exclude={"password"})
    row |= {"owner_id": user, "share_token": secrets.token_urlsafe(24)}
    if body.password:
        row["password_hash"] = hash_password(body.password)
    created = cast(dict[str, Any], db().table("summaries").insert(row).execute().data[0])
    return clean(created)


@api.get("/summaries/{id}")
def get_summary(id: UUID, user: str = Depends(current_user)):
    s = own("summaries", id, user)
    return clean(s) | {"messages": messages_of(s["id"])}


@api.patch("/summaries/{id}")
def patch_summary(id: UUID, body: SummaryPatch, user: str = Depends(current_user)):
    s = own("summaries", id, user)
    changes = body.model_dump(mode="json", exclude_unset=True)
    # ใบที่ลูกค้าอนุมัติแล้ว แก้เนื้อหาไม่ได้ (ต่ออายุลิงก์ได้)
    if s["status"] == "approved" and set(changes) - {"expires_at"}:
        raise HTTPException(409, "summary already approved")
    if not changes:
        return clean(s)
    return clean(one(db().table("summaries").update(changes).eq("id", s["id"]).eq("owner_id", user)))


@api.delete("/summaries/{id}", status_code=204)
def delete_summary(id: UUID, user: str = Depends(current_user)):
    own("summaries", id, user)
    # ลบยอดค้างรับของใบนี้ด้วย (task ยังเก็บไว้)
    db().table("transactions").delete().eq("summary_id", str(id)).eq("owner_id", user).eq("type", "pending").execute()
    db().table("summaries").delete().eq("id", str(id)).eq("owner_id", user).execute()


@api.post("/summaries/{id}/messages", status_code=201)
def owner_message(id: UUID, body: MessageIn, user: str = Depends(current_user)):
    own("summaries", id, user)
    return add_message(str(id), "owner", body.message)


@api.post("/summaries/{id}/ai-polish")
def ai_polish(id: UUID, body: PolishIn, user: str = Depends(current_user)):
    own("summaries", id, user)
    check_rate_limit(f"ai:{user}", limit=10, window_sec=60)
    llm_key = os.getenv("LLM_API_KEY") or os.getenv("GEMINI_API_KEY")
    if not (llm_key and os.getenv("LLM_MODEL") and os.getenv("LLM_URL")):
        raise HTTPException(503, "LLM is not configured")
    prompt = ("จัดโน้ตดิบเป็นใบสรุปงานภาษาไทย ตอบเป็น JSON เท่านั้น มี key: title, client_name, scope, "
              "total_amount (number), due_date (YYYY-MM-DD หรือ null), terms ห้ามแต่งข้อมูลที่ไม่มีในโน้ต")
    try:
        res = httpx.post(
            os.environ["LLM_URL"],
            headers={"Authorization": f"Bearer {llm_key}"},
            json={"model": os.environ["LLM_MODEL"], "messages": [
                {"role": "system", "content": prompt}, {"role": "user", "content": body.note}]},
            timeout=60,
        )
        res.raise_for_status()
        text = res.json()["choices"][0]["message"]["content"]
        raw_obj = json.loads(text[text.index("{"): text.rindex("}") + 1])
        # validate ผลลัพธ์จาก LLM ผ่าน Pydantic กันคีย์แปลกปลอมหรือค่าผิดปกติ
        return SummaryDraftOut.model_validate(raw_obj).model_dump(mode="json")
    except (httpx.HTTPError, KeyError, ValueError) as e:
        logger.warning("LLM request failed: %s", type(e).__name__)
        raise HTTPException(502, "LLM request failed")


# ---------- public portal ----------
class PasswordRequired(Exception):
    pass


@app.exception_handler(PasswordRequired)
def password_required(_, __):
    return JSONResponse({"code": "PASSWORD_REQUIRED"}, status_code=401)


def public_summary(
    token: str,
    request: Request,
    x_summary_password: str = Header("", alias="X-Summary-Password"),
) -> dict[str, Any]:
    s = one(db().table("summaries").select("*").eq("share_token", token))
    # ห้ามลูกค้าเข้าถึงฉบับร่าง
    if s["status"] == "draft":
        raise HTTPException(404, "not found")
    if s["expires_at"]:
        expires = datetime.fromisoformat(s["expires_at"])
        if expires.replace(tzinfo=expires.tzinfo or TZ) < datetime.now(TZ):
            raise HTTPException(410, "link expired")
    if s["password_hash"]:
        client_ip = request.client.host if request.client else "unknown"
        check_rate_limit(f"pw:{token}:{client_ip}", limit=10, window_sec=300)
        if not x_summary_password or not check_password(x_summary_password, s["password_hash"]):
            raise PasswordRequired
    return s


@api.get("/public/summaries/{token}")
def public_get(s: dict = Depends(public_summary)):
    hidden = {"password_hash", "owner_id"}
    return {k: v for k, v in s.items() if k not in hidden} | {"messages": messages_of(s["id"])}


@api.post("/public/summaries/{token}/messages", status_code=201)
def public_message(body: MessageIn, s: dict = Depends(public_summary)):
    return add_message(s["id"], "client", body.message)


@api.post("/public/summaries/{token}/approve")
def approve(s: dict = Depends(public_summary)):
    if s["status"] == "draft":
        raise HTTPException(409, "summary not sent yet")
    db().rpc("approve_summary", {"p_id": s["id"]}).execute()
    return {"status": "approved"}


@api.post("/public/summaries/{token}/revision")
def revision(body: RevisionIn, s: dict = Depends(public_summary)):
    if s["status"] not in ("sent", "revision"):
        raise HTTPException(409, "summary cannot be revised")
    one(db().table("summaries").update({"status": "revision"}).eq("id", s["id"]).neq("status", "approved"))
    add_message(s["id"], "client", body.note)
    return {"status": "revision"}


# ---------- planner ----------
@api.get("/tasks")
def list_tasks(user: str = Depends(current_user)):
    return fetch_all("tasks", user)


@api.post("/tasks", status_code=201)
def create_task(body: TaskIn, user: str = Depends(current_user)):
    return db().table("tasks").insert(body.model_dump(mode="json") | {"owner_id": user}).execute().data[0]


@api.patch("/tasks/{id}")
def patch_task(id: UUID, body: TaskPatch, user: str = Depends(current_user)):
    task = own("tasks", id, user)
    changes = body.model_dump(mode="json", exclude_unset=True)
    return one(db().table("tasks").update(changes).eq("id", task["id"]).eq("owner_id", user)) if changes else task


@api.delete("/tasks/{id}", status_code=204)
def delete_task(id: UUID, user: str = Depends(current_user)):
    own("tasks", id, user)
    db().table("tasks").delete().eq("id", str(id)).eq("owner_id", user).execute()


def plan(tasks: list, start: date, per_day: int = 3) -> list:
    # shortcut: วันละ 3 งาน ไม่เว้นวันหยุด, ปรับเมื่อมีตารางเวลาทำงานจริง
    todo = sorted((t for t in tasks if t["status"] != "done"),
                  key=lambda t: (PRIORITY[t["priority"]], t["due_at"] or "9999"))
    return [t | {"day_slot": (start + timedelta(days=i // per_day)).isoformat()} for i, t in enumerate(todo)]


@api.post("/tasks/auto-reschedule")
def auto_reschedule(user: str = Depends(current_user)):
    for t in plan(fetch_all("tasks", user), datetime.now(TZ).date()):
        db().table("tasks").update({"day_slot": t["day_slot"]}).eq("id", t["id"]).eq("owner_id", user).execute()
    return fetch_all("tasks", user)


# ---------- analytics ----------
@api.get("/analytics")
def analytics(range: Literal["month", "year"] = "month", user: str = Depends(current_user)):
    rows = fetch_all("transactions", user, "date")
    today = datetime.now(TZ).date()
    period = month_of(today) if range == "month" else str(today.year)
    selected = [r for r in rows if r["date"].startswith(period)]
    income, expense = total(selected, "income"), total(selected, "expense")
    pending = total(rows, "pending")  # ยอดค้างรับนับทุกช่วงเวลา
    months = [month_of(today, i) for i in (5, 4, 3, 2, 1, 0)]
    return {
        "income": income,
        "pending": pending,
        "expense": expense,
        "profit": round(income - expense, 2),
        "monthly": [{"month": m, "income": total(rows, "income", m), "expense": total(rows, "expense", m)}
                    for m in months],
        "ai_summary": f"รายรับ {income:,.2f} รายจ่าย {expense:,.2f} กำไร {income - expense:,.2f} ค้างรับ {pending:,.2f} บาท",
        "transactions": selected[::-1],
        "uploaded_files": fetch_all("uploaded_files", user),
    }


def parse_csv(raw: bytes) -> list:
    """หัวคอลัมน์: date,type,amount,description (date = YYYY-MM-DD)"""
    for encoding in ("utf-8-sig", "cp874"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("unsupported encoding")
    rows = []
    for line, r in enumerate(csv.DictReader(io.StringIO(text)), start=2):
        if len(rows) >= MAX_CSV_ROWS:
            raise ValueError(f"exceeds maximum {MAX_CSV_ROWS} rows")
        try:
            kind = r["type"].strip().lower()
            amount = float(r["amount"].replace(",", ""))
            if kind not in ("income", "expense", "pending") or not 0 <= amount < 1e10:
                raise ValueError
            desc = (r.get("description") or "").strip()[:500]
            rows.append({"date": date.fromisoformat(r["date"].strip()).isoformat(), "type": kind,
                        "amount": amount, "description": desc})
        except (KeyError, ValueError, AttributeError):
            raise ValueError(f"invalid row at line {line}")
    if not rows:
        raise ValueError("file has no data")
    return rows


def safe_filename(name: str | None) -> str:
    cleaned = os.path.basename(name or "upload.csv").replace("\r", "").replace("\n", "")[:200]
    if not cleaned.lower().endswith(".csv"):
        raise HTTPException(415, "only .csv files are supported")
    return cleaned


@api.post("/analytics/upload", status_code=201)
def upload(file: UploadFile, user: str = Depends(current_user)):
    filename = safe_filename(file.filename)
    raw = file.file.read(MAX_UPLOAD + 1)
    if len(raw) > MAX_UPLOAD:
        raise HTTPException(413, "file larger than 10 MB")
    try:
        rows = parse_csv(raw)
    except (ValueError, csv.Error) as e:
        raise HTTPException(422, str(e))
    saved = cast(
        dict[str, Any],
        db().table("uploaded_files").insert({"owner_id": user, "filename": filename}).execute().data[0],
    )
    try:
        db().table("transactions").insert([r | {"owner_id": user, "file_id": saved["id"]} for r in rows]).execute()
    except Exception:
        db().table("uploaded_files").delete().eq("id", saved["id"]).eq("owner_id", user).execute()
        raise
    return saved | {"rows": len(rows)}


@api.delete("/analytics/files/{id}", status_code=204)
def delete_file(id: UUID, user: str = Depends(current_user)):
    own("uploaded_files", id, user)
    db().table("uploaded_files").delete().eq("id", str(id)).eq("owner_id", user).execute()  # transactions ถูกลบตาม (cascade)


app.include_router(api)