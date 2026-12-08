-- Per-user FCM device tokens.
-- Run this in the Supabase SQL editor (or `supabase db push`).

create table if not exists public.device_tokens (
    id uuid primary key default gen_random_uuid(),
    -- Owner of the device. Cascades when the account is deleted.
    user_id uuid not null references public.users (id) on delete cascade,
    -- FCM registration token. Globally unique: one row per app install.
    token text not null,
    platform text not null default 'unknown'
        check (platform in ('android', 'ios', 'web', 'unknown')),
    device_id text,
    app_version text,
    created_at timestamptz not null default now(),
    last_seen_at timestamptz not null default now()
);

-- Target of `upsert(..., on_conflict="token")`. Also stops the same device from
-- accumulating duplicate rows when a user logs in repeatedly.
create unique index if not exists device_tokens_token_key
    on public.device_tokens (token);

create index if not exists device_tokens_user_id_idx
    on public.device_tokens (user_id);

-- Reached only by the backend with the service-role key, which bypasses RLS and
-- scopes every query by the authenticated user id. RLS with no policies keeps the
-- publishable key out entirely.
alter table public.device_tokens enable row level security;
