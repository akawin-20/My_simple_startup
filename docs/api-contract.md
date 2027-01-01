# API Contract — AutoWork (Frontend ↔ Backend)

> **Frontend:** Next.js (App Router + TypeScript + Tailwind CSS) — `frontend/`  
> **Backend (ของคุณ):** Python (FastAPI) + Supabase (PostgreSQL + Storage + Realtime)  
> **Base URL (env):** `NEXT_PUBLIC_API_URL` (เช่น `http://localhost:8000/api`)  
> **Mock Mode (env):** `NEXT_PUBLIC_USE_MOCK=true` (ตั้งเป็น `false` เมื่อเชื่อม Backend จริง)

---

## 1. การยืนยันตัวตน (Auth)
- ใช้ Supabase Auth (JWT Bearer Token) ส่งใน header: `Authorization: Bearer <access_token>`
- **ข้อยกเว้น (Public Endpoints):** `/api/public/summaries/{token}*` ลูกค้าปลายทางเรียกได้โดย **ไม่ต้องล็อกอิน**

---

## 2. รายการ Endpoints ทั้งหมด

### A. Dashboard
| Method | Endpoint | คำอธิบาย |
| :--- | :--- | :--- |
| `GET` | `/api/dashboard` | ดึง KPI + ดีลล่าสุด + งานถัดไปรวมในครั้งเดียว |

**Response `200 OK`:**
```json
{
  "urgent_tasks_count": 3,
  "pending_deals_count": 2,
  "pending_deals_amount": 18500,
  "monthly_income": 42000,
  "income_change_pct": 18,
  "recent_summaries": [],
  "upcoming_tasks": []
}
```

---

### B. Client Summaries & Chat (Phase 1)
| Method | Endpoint | คำอธิบาย |
| :--- | :--- | :--- |
| `GET` | `/api/summaries` | รายการใบสรุปทั้งหมดของเจ้าของบัญชี |
| `POST` | `/api/summaries` | สร้างใบสรุปใหม่ (สุ่ม `share_token` อัตโนมัติ) |
| `GET` | `/api/summaries/{id}` | รายละเอียดใบสรุป + ประวัติแชท `messages` |
| `PATCH` | `/api/summaries/{id}` | แก้ไข `title`, `client_name`, `scope`, `total_amount`, `due_date`, `terms`, `status`, `expires_at` |
| `DELETE` | `/api/summaries/{id}` | ลบใบสรุป |
| `POST` | `/api/summaries/{id}/messages` | เจ้าของงานส่งข้อความแชท (`{ "message": "..." }`) |
| `POST` | `/api/summaries/{id}/ai-polish` | ส่งโน้ตดิบให้ LLM จัดรูปเป็นใบสรุปงาน |

---

### C. Public Client Portal — ไม่ต้องล็อกอิน (Phase 1)
| Method | Endpoint | คำอธิบาย |
| :--- | :--- | :--- |
| `GET` | `/api/public/summaries/{token}` | ดึงใบสรุปและแชทสำหรับลูกค้า (รองรับ `?password=...` หากตั้งรหัสผ่าน) |
| `POST` | `/api/public/summaries/{token}/messages` | ลูกค้าส่งข้อความ (`{ "message": "..." }`) |
| `POST` | `/api/public/summaries/{token}/approve` | **สำคัญ:** ลูกค้ากดยืนยันอนุมัติ → อัปเดต `status=approved` + **สร้าง `tasks` ใน Auto-Planner** + **สร้าง `transactions` ประเภท `pending` อัตโนมัติ** |
| `POST` | `/api/public/summaries/{token}/revision` | ลูกค้าขอปรับแก้ (`{ "note": "..." }`) → อัปเดต `status=revision` + บันทึกข้อความลงแชท |

**Response เมื่อ `token` หมดอายุ / ไม่พบ:** `404` หรือ `410 Gone`  
**Response เมื่อติดรหัสผ่าน:** `401` (`{ "code": "PASSWORD_REQUIRED" }`)

---

### D. Auto-Planner (Phase 2)
| Method | Endpoint | คำอธิบาย |
| :--- | :--- | :--- |
| `GET` | `/api/tasks` | ดึงงานทั้งหมดของเจ้าของบัญชี |
| `POST` | `/api/tasks` | สร้างงานใหม่ |
| `PATCH` | `/api/tasks/{id}` | แก้ไขวัน (`day_slot`), `status` (`todo`/`doing`/`done`), `priority` |
| `DELETE` | `/api/tasks/{id}` | ลบงาน |
| `POST` | `/api/tasks/auto-reschedule` | จัดลำดับและวันทำงานใหม่อัตโนมัติตาม `priority` และ `due_at` |

---

### E. Analytics & Finance (Phase 3)
| Method | Endpoint | คำอธิบาย |
| :--- | :--- | :--- |
| `GET` | `/api/analytics?range=month` | สรุป `income`, `pending`, `expense`, `profit`, กราฟรายเดือน, `ai_summary`, `transactions`, `uploaded_files` |
| `POST` | `/api/analytics/upload` | `multipart/form-data` (field: `file`) จำกัด 10 MB, รองรับ UTF-8 และ TIS-620/CP874 |
| `DELETE` | `/api/analytics/files/{id}` | ลบไฟล์ที่อัปโหลดและรายการที่ผูกกับไฟล์นั้น (PDPA) |

---

## 3. Data Types หลัก (อิงจาก Database Schema 6 ตาราง)
```ts
type SummaryStatus = 'draft' | 'sent' | 'approved' | 'revision';
type TaskPriority = 'urgent' | 'high' | 'medium' | 'normal';
type TaskStatus = 'todo' | 'doing' | 'done';
type TransactionType = 'income' | 'expense' | 'pending';
```
*(ดู TypeScript interfaces ฉบับเต็มได้ที่ `frontend/src/lib/types.ts`)*
