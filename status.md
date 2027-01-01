# Project Status — All-in-One Automation Web App (Startup MVP)

> **อ้างอิงพิมพ์เขียว:** `automation-webapp-blueprint.pdf`  
> **อัปเดตล่าสุด:** 2027-01-01  
> **สถานะปัจจุบัน:** 🎉 **ผ่านการทดสอบ End-to-End ครบ 17/17 เคสบนระบบจริง (Next.js ↔ FastAPI ↔ Supabase Auth & PostgreSQL) แล้ว! พร้อมขึ้น GitHub & Deploy**

---

## 1. ภาพรวมโปรเจกต์
แพลตฟอร์ม **Workspace อัตโนมัติครบวงจร** สำหรับฟรีแลนซ์ ครีเอเตอร์ และธุรกิจรายเล็ก โดยเชื่อม 3 โมดูลหลักเข้าด้วยกันเป็น **Single Source of Truth**:
1. **Client Portal (`/summaries/[id]`, `/p/[token]`)** — ใบสรุปงาน + แชท + ลิงก์ให้ลูกค้ากดอนุมัติได้โดยไม่ต้องล็อกอิน
2. **Auto-Planner (`/planner`)** — ปฏิทินรายสัปดาห์ / Kanban ลากสลับได้ + จัดตารางใหม่อัตโนมัติเมื่อมีงานด่วน
3. **Analytics & Finance (`/analytics`)** — อัปโหลด Excel/CSV + ดึงยอดจากใบสรุปงาน + สรุปกราฟภาษาไทยอัตโนมัติ

**Tech Stack ตามแผน:**
- **Frontend:** Next.js (React) + Tailwind CSS + PWA + shadcn/ui + Recharts + dnd-kit
- **Backend:** Python (FastAPI) + Pandas + OpenPyXL *(เริ่ม Phase 3 หรือแยกเมื่อจำเป็น)*
- **Database & Auth:** Supabase (PostgreSQL + Storage + Realtime + RLS)
- **AI Layer:** LLM API (เช่น Gemini API)
- **Hosting:** Vercel (Frontend) + Railway/Render (API)

---

## 2. ความคืบหน้าแต่ละเฟส (Roadmap)

### ✅ การเตรียมข้อมูล & พิมพ์เขียว
- [x] อ่านและสรุปพิมพ์เขียว `automation-webapp-blueprint.pdf`
- [x] สร้างไฟล์ติดตามสถานะ `status.md`

### ✅ ขั้นตอนออกแบบ UX/UI & Wireframe (ลำดับ B → C → A เสร็จครบ)
- [x] **B:** กำหนด Design System, User Flow, Wireframe 5 หน้าหลัก และ 2 Template ภาษาไทย (`design/ux-wireframe-spec.md`)
  - [x] `/dashboard` — Dashboard รวม (เจ้าของงาน)
  - [x] `/summaries/[id]` — สร้างใบสรุป & แชท (เจ้าของงาน)
  - [x] `/p/[token]` — หน้าแชร์ให้ลูกค้า (ลูกค้า, ไม่ต้องล็อกอิน)
  - [x] `/planner` — Auto-Planner (เจ้าของงาน)
  - [x] `/analytics` — วิเคราะห์การเงิน (เจ้าของงาน)
- [x] **C:** สร้างหน้าจอออกแบบทั้ง 5 หน้า + Color Variables ใน Figma (`https://www.figma.com/design/VW9rC6Dcs8gHaxzkNDaZ0i`)
- [x] **A:** ทำ Interactive HTML Prototype (`design/prototype.html`) เปิดคลิกทดลอง flow ได้จริงครบทั้ง 3 โมดูล

### 🟡 แบ่งงานพัฒนา (Frontend + Backend Hardening เสร็จพร้อมเชื่อม End-to-End)
- [x] **Frontend (`frontend/`):** Next.js App Router + Tailwind CSS + `IBM Plex Sans Thai` + TypeScript
  - [x] API Contract สำหรับเชื่อม Backend (`docs/api-contract.md`)
  - [x] Typed API Client + Mock Mode Toggle + `X-Summary-Password` Header + `Bearer` Token (`frontend/src/lib/api.ts`, `frontend/src/lib/types.ts`)
  - [x] Loading Skeletons (Shimmer) + Micro-interactions / Motion (`src/components/Skeletons.tsx`, `src/app/globals.css`)
  - [x] `/dashboard` — Dashboard รวม
  - [x] `/summaries/[id]` — สร้างใบสรุป & แชท (เจ้าของงาน)
  - [x] `/p/[token]` — หน้าแชร์ให้ลูกค้า (ไม่ต้องล็อกอิน + หน้ากรอกรหัสผ่าน)
  - [x] `/planner` — Auto-Planner (ปฏิทินรายสัปดาห์ / Kanban + Auto-reschedule)
  - [x] `/login` — เข้าสู่ระบบ / สมัครสมาชิก (Supabase Auth + ปุ่มออกจากระบบ)
  - [x] `/analytics` — วิเคราะห์การเงิน (อัปโหลด CSV จริง + กราฟ + AI สรุปไทย + PDPA)
- [x] **Backend (`backend/main.py`):** FastAPI + Security Hardening (Header password, Rate limit, บล็อก `draft`, Validate LLM JSON, Safe CSV upload, Defense-in-depth `owner_id`)
- [x] **Database SQL (`backend/supabase_schema.sql`):** ตาราง 5 ตาราง + RLS + RPC `approve_summary` (idempotent & revoke public/anon/authenticated)
- [x] **งานเชื่อมระบบ & ทดสอบ:** รัน `supabase_schema.sql` + `GRANT service_role`, เพิ่มหน้า `/settings` (ตั้งค่าบัญชี / PDPA), ดึงชื่อจริงจาก Supabase Auth และผ่าน E2E Test **17/17 เคส** (รวมความปลอดภัย & Idempotency & PDPA cascade delete)

### ⬜ Phase 1: MVP แรก — ใบสรุปงาน & แชทลูกค้า
- [ ] ระบบสมัครสมาชิก / ล็อกอิน (Supabase Auth)
- [ ] Database Schema 6 ตาราง + RLS (`users`, `client_summaries`, `summary_messages`, `tasks`, `transactions`, `uploaded_files`)
- [ ] สร้าง/แก้ไขใบสรุปงาน & สร้าง `share_token`
- [ ] หน้าลูกค้า `/p/[token]` พร้อมแชท Realtime และปุ่ม "ยืนยันอนุมัติ" / "ขอปรับแก้"
- [ ] แจ้งเตือนอีเมลพื้นฐาน (เช่น Resend)
- [ ] ทดสอบกับกลุ่มเป้าหมายจริง 5–10 คน

### ⬜ Phase 2: Auto-Planner & เชื่อมระบบอัตโนมัติ
- [ ] หน้าปฏิทินรายสัปดาห์ / Kanban Board (`dnd-kit`)
- [ ] Automation: "ลูกค้าอนุมัติงาน = สร้าง Task และเดดไลน์อัตโนมัติ"
- [ ] ปุ่มจัดตารางใหม่อัตโนมัติเมื่อแทรกงานด่วน

### ⬜ Phase 3: วิเคราะห์ยอดขาย / การเงินแบบไม่ต้องเขียนสูตร
- [ ] อัปโหลดไฟล์ Excel/CSV (จำกัด 10 MB, รองรับ UTF-8 และ TIS-620/CP874)
- [ ] เชื่อม FastAPI + Pandas + OpenPyXL ทำความสะอาดข้อมูล
- [ ] กราฟ `Recharts` + AI สรุปเป็นภาษาไทย + ดึงยอดจาก `client_summaries` มารวม

---

## 3. เช็กลิสต์ก่อนเริ่มเขียนโค้ด (จาก Blueprint)

### บัญชีและเครื่องมือพัฒนา
- [ ] GitHub Repository (แยกหรือรวม frontend/backend)
- [ ] บัญชี Supabase สำหรับ Database & Auth
- [ ] บัญชี Vercel และ Railway หรือ Render
- [ ] API Key ของ AI (LLM) สำหรับฟีเจอร์สรุปผล
- [ ] ชื่อโดเมน (ซื้อเมื่อพร้อมเปิดให้คนนอกลองใช้)

### งานออกแบบและทดสอบ
- [x] Figma หรือ Wireframe หน้าจอหลัก 5 หน้า
- [ ] ไฟล์ Excel/CSV ตัวอย่าง 3–5 รูปแบบไว้ทดสอบ
- [x] Template ใบสรุปงานมาตรฐานภาษาไทย 2 แบบ
- [ ] กลุ่มคนทดสอบจริง (ฟรีแลนซ์/ร้านค้า) 5–10 คน
- [ ] แผนหารายได้ (เช่น ฟรีจำกัดโปรเจกต์ + รายเดือน)

---

## 4. บันทึกการตัดสินใจ (Decisions Log)
| วันที่ | การตัดสินใจ | หมายเหตุ |
| :--- | :--- | :--- |
| 2027-01-01 | เริ่มต้นที่ขั้นตอนที่ 2: ออกแบบ UX/UI & Wireframe | เน้นออกแบบ Phase 1 ก่อนเพื่อส่งต่อให้โค้ดและทดสอบได้เร็ว |
| 2027-01-01 | แก้ช่องโหว่ Backend และจูน Frontend ให้ตรงกับ `backend/main.py` | เปลี่ยนรหัสผ่านเป็น `X-Summary-Password`, บล็อก `draft`, เพิ่ม rate limit |
| 2027-01-01 | เพิ่ม Shimmer Skeletons & Micro-interactions ทั้ง 5 หน้า | รองรับ `prefers-reduced-motion` และพร้อมเชื่อม Backend จริง |
