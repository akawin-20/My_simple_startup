# AutoWork — All-in-One Automation Web App (Startup MVP)

แพลตฟอร์ม **Workspace อัตโนมัติครบวงจร** สำหรับฟรีแลนซ์ ครีเอเตอร์ และธุรกิจรายเล็ก เชื่อม 3 โมดูลเข้าด้วยกันเป็น **Single Source of Truth**:

1. **Client Portal (`/summaries/[id]`, `/p/[token]`)** — สร้างใบสรุปงาน & แชท Realtime พร้อมลิงก์ให้ลูกค้าเปิดดู พิมพ์ตอบ และกด **"ยืนยันอนุมัติงาน"** ได้โดยไม่ต้องสมัครสมาชิก (รองรับรหัสผ่านผ่าน Header `X-Summary-Password`)
2. **Auto-Planner (`/planner`)** — ปฏิทินรายสัปดาห์ / บอร์ด Kanban ที่รับ Task อัตโนมัติเมื่อลูกค้าอนุมัติใบสรุป พร้อมปุ่มจัดตารางใหม่อัตโนมัติเมื่อมีงานด่วน
3. **Analytics & Finance (`/analytics`)** — อัปโหลดไฟล์ CSV (รองรับ UTF-8 และ CP874, จำกัด 10 MB) รวมยอดรอเก็บจากใบสรุปงาน พร้อมกราฟและสรุปภาษาไทย + ลบไฟล์ได้ตามหลัก PDPA

---

## โครงสร้างโปรเจกต์
```text
AutoWeb/
├── frontend/          # Next.js (App Router) + Tailwind CSS + TypeScript + Supabase Auth
├── backend/           # FastAPI + Supabase (PostgreSQL + Auth + RLS)
│   ├── main.py
│   ├── requirements.txt
│   ├── Procfile
│   └── supabase_schema.sql
├── design/            # UX/UI Spec & Interactive HTML Prototype
├── docs/              # API Contract & Sample CSVs
│   ├── api-contract.md
│   └── samples/
└── status.md          # Roadmap & Progress Tracker
```

---

## วิธีรันในเครื่อง (Local Development)

### 1. ตั้งค่าฐานข้อมูล Supabase
เปิด **Supabase Dashboard → SQL Editor** แล้ววางไฟล์ `backend/supabase_schema.sql` กด **Run** (สร้าง 5 ตาราง + เปิด RLS + `GRANT service_role` + RPC `approve_summary` แบบ atomic/idempotent)

### 2. Backend (`backend/`)
สร้างไฟล์ `backend/.env`:
```env
SUPABASE_URL=https://<project-ref>.supabase.co
SUPABASE_ANON_KEY=<publishable-key>
SUPABASE_SERVICE_ROLE_KEY=<secret-key>
FRONTEND_ORIGIN=http://localhost:3000
```
รันเซิร์ฟเวอร์:
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload
```
API Docs: `http://localhost:8000/docs`

### 3. Frontend (`frontend/`)
สร้างไฟล์ `frontend/.env.local` (คัดลอกจาก `frontend/.env.example`):
```env
NEXT_PUBLIC_USE_MOCK=false
NEXT_PUBLIC_API_URL=http://localhost:8000/api
NEXT_PUBLIC_SUPABASE_URL=https://<project-ref>.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=<publishable-key>
```
*(ห้ามใส่ `SUPABASE_SERVICE_ROLE_KEY` ใน Frontend)*

รันเซิร์ฟเวอร์:
```powershell
cd frontend
npm install
npm run dev
```
เปิดเว็บที่: `http://localhost:3000` (จะพาไปหน้า `/login` อัตโนมัติ)

---

## Deploy ขึ้นใช้งานจริง
- **Backend (`backend/`) → Render / Railway**
  - Root Directory: `backend`
  - Build Command: `pip install -r requirements.txt`
  - Start Command: `uvicorn main:app --host 0.0.0.0 --port $PORT`
  - Env: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `FRONTEND_ORIGIN`
- **Frontend (`frontend/`) → Vercel**
  - Root Directory: `frontend`
  - Env: `NEXT_PUBLIC_USE_MOCK=false`, `NEXT_PUBLIC_API_URL=https://<backend-url>/api`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`
- หลังได้ URL ของ Vercel ให้กลับมาอัปเดต `FRONTEND_ORIGIN` ใน Backend และ **Site URL** ใน Supabase Auth

---

## ความปลอดภัย & PDPA
- เปิด Row Level Security (RLS) บน Supabase ทุกตาราง
- รหัสผ่านลิงก์ลูกค้าส่งผ่าน HTTP Header `X-Summary-Password` (ไม่ผ่าน URL query) + `scrypt` hash + rate limit
- บล็อกการเข้าถึงใบสรุปสถานะ `draft` จากลิงก์สาธารณะ
- รองรับลบไฟล์ CSV พร้อมลบรายการที่ผูกไว้แบบ cascade (PDPA)
- ผ่านการทดสอบ End-to-End ครบ 17/17 เคส
