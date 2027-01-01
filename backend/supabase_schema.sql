-- AutoWork — Supabase SQL Schema & RPC (ตรงกับ backend/main.py 100%)
-- วิธีใช้: คัดลอกทั้งหมดไปวางใน Supabase Dashboard -> SQL Editor -> Run

create extension if not exists pgcrypto;

-- 1) ตาราง summaries (ใบสรุปงาน & ลิงก์แชร์ให้ลูกค้า)
create table if not exists public.summaries (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid references auth.users(id) on delete cascade not null,
  title text not null,
  client_name text not null default '',
  share_token text unique not null,
  scope text not null default '',
  total_amount numeric(12,2) not null default 0 check (total_amount >= 0),
  due_date date,
  terms text not null default '',
  status text not null default 'draft' check (status in ('draft','sent','approved','revision')),
  expires_at timestamptz,
  password_hash text,
  created_at timestamptz not null default now()
);

-- 2) ตาราง messages (แชทระหว่างเจ้าของงานและลูกค้า)
create table if not exists public.messages (
  id uuid primary key default gen_random_uuid(),
  summary_id uuid references public.summaries(id) on delete cascade not null,
  sender text not null check (sender in ('owner','client')),
  message text not null,
  created_at timestamptz not null default now()
);

-- 3) ตาราง tasks (งานใน Auto-Planner)
create table if not exists public.tasks (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid references auth.users(id) on delete cascade not null,
  summary_id uuid references public.summaries(id) on delete set null,
  title text not null,
  due_at timestamptz,
  day_slot date,
  status text not null default 'todo' check (status in ('todo','doing','done')),
  priority text not null default 'normal' check (priority in ('urgent','high','medium','normal')),
  created_at timestamptz not null default now()
);

-- 4) ตาราง uploaded_files (ประวัติไฟล์ CSV ตามหลัก PDPA)
create table if not exists public.uploaded_files (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid references auth.users(id) on delete cascade not null,
  filename text not null,
  created_at timestamptz not null default now()
);

-- 5) ตาราง transactions (รายรับ รายจ่าย และยอดรอเก็บ)
create table if not exists public.transactions (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid references auth.users(id) on delete cascade not null,
  summary_id uuid references public.summaries(id) on delete set null,
  file_id uuid references public.uploaded_files(id) on delete cascade,
  date date not null default current_date,
  type text not null check (type in ('income','expense','pending')),
  amount numeric(12,2) not null check (amount >= 0),
  description text not null default '',
  created_at timestamptz not null default now()
);

-- เปิด Row Level Security (RLS) ทุกตาราง
alter table public.summaries enable row level security;
alter table public.messages enable row level security;
alter table public.tasks enable row level security;
alter table public.uploaded_files enable row level security;
alter table public.transactions enable row level security;

-- นโยบายให้เจ้าของเห็น/แก้เฉพาะข้อมูลตัวเอง
drop policy if exists "summaries_owner_all" on public.summaries;
create policy "summaries_owner_all" on public.summaries
  for all using (auth.uid() = owner_id) with check (auth.uid() = owner_id);

drop policy if exists "messages_owner_all" on public.messages;
create policy "messages_owner_all" on public.messages
  for all using (
    exists (
      select 1 from public.summaries s
      where s.id = messages.summary_id and s.owner_id = auth.uid()
    )
  );

drop policy if exists "tasks_owner_all" on public.tasks;
create policy "tasks_owner_all" on public.tasks
  for all using (auth.uid() = owner_id) with check (auth.uid() = owner_id);

drop policy if exists "uploaded_files_owner_all" on public.uploaded_files;
create policy "uploaded_files_owner_all" on public.uploaded_files
  for all using (auth.uid() = owner_id) with check (auth.uid() = owner_id);

drop policy if exists "transactions_owner_all" on public.transactions;
create policy "transactions_owner_all" on public.transactions
  for all using (auth.uid() = owner_id) with check (auth.uid() = owner_id);

-- 6) RPC: approve_summary (Atomic + Idempotent)
-- กดอนุมัติซ้ำจะไม่สร้าง Task หรือ Transaction เบิ้ล
create or replace function public.approve_summary(p_id uuid)
returns void
language plpgsql
security definer
set search_path = public
as $$
declare
  v_s public.summaries%rowtype;
begin
  select * into v_s from public.summaries where id = p_id for update;
  if not found then
    raise exception 'summary not found';
  end if;

  if v_s.status = 'approved' then
    return;
  end if;

  update public.summaries
  set status = 'approved'
  where id = p_id;

  insert into public.messages (summary_id, sender, message)
  values (p_id, 'client', '✓ ยืนยันอนุมัติใบสรุปงานเรียบร้อยแล้ว');

  insert into public.tasks (owner_id, summary_id, title, due_at, day_slot, priority, status)
  values (
    v_s.owner_id,
    v_s.id,
    'ส่งงาน: ' || v_s.title,
    case when v_s.due_date is not null then (v_s.due_date::timestamp at time zone 'Asia/Bangkok') else null end,
    coalesce(v_s.due_date, current_date),
    'high',
    'todo'
  );

  insert into public.transactions (owner_id, summary_id, date, type, amount, description)
  values (
    v_s.owner_id,
    v_s.id,
    current_date,
    'pending',
    v_s.total_amount,
    v_s.title || case when v_s.client_name <> '' then ' • ' || v_s.client_name else '' end
  );
end;
$$;

-- ให้สิทธิ์เฉพาะ service_role (Backend) เข้าถึงตารางทั้งหมดได้
-- (จำเป็นเมื่อปิดตัวเลือก Grant API access to new tables automatically ใน Supabase)
grant usage on schema public to service_role;
grant select, insert, update, delete on table
  public.summaries,
  public.messages,
  public.tasks,
  public.uploaded_files,
  public.transactions
to service_role;

-- จำกัดสิทธิ์เรียก RPC เฉพาะ backend (service_role) เท่านั้น
revoke all on function public.approve_summary(uuid) from public, anon, authenticated;
grant execute on function public.approve_summary(uuid) to service_role;
