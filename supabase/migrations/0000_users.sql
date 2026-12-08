-- Application accounts. Supabase Auth is not used: passwords are scrypt hashes
-- written by the backend, and sessions are JWTs signed with JWT_SECRET.
create table if not exists public.users (
    id uuid primary key default gen_random_uuid(),
    email text not null unique check (email = lower(email)),
    password_hash text not null,
    full_name text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- Only the backend reaches this table, through the service-role key. RLS with no
-- policies means the publishable/anon key can read nothing, ever.
alter table public.users enable row level security;
