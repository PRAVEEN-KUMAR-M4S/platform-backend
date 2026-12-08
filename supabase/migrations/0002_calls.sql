-- Audio/video call sessions. A room exists per call; both participants log in to
-- `room_id` with a token scoped to it by the backend.
create table if not exists public.calls (
    id uuid primary key default gen_random_uuid(),
    room_id text not null unique,
    caller_id uuid not null references public.users (id) on delete cascade,
    callee_id uuid not null references public.users (id) on delete cascade,
    call_type text not null default 'video'
        check (call_type in ('audio', 'video')),
    status text not null default 'ringing'
        check (status in ('ringing', 'accepted', 'declined', 'ended')),
    created_at timestamptz not null default now(),
    answered_at timestamptz,
    ended_at timestamptz,
    constraint calls_participants_differ check (caller_id <> callee_id)
);

create index if not exists calls_caller_id_idx on public.calls (caller_id, created_at desc);
create index if not exists calls_callee_id_idx on public.calls (callee_id, created_at desc);

-- Reached only by the backend with the service-role key; RLS with no policies keeps
-- the publishable key out.
alter table public.calls enable row level security;
