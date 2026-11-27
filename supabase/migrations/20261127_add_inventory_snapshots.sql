-- Apply this migration to an existing SecondServe Supabase project.
-- It is safe to run more than once.
create extension if not exists pgcrypto;

create table if not exists public.inventory_snapshots (
    id uuid primary key default gen_random_uuid(),
    product_id uuid not null references public.products(id) on delete cascade,
    snapshot_date date not null,
    captured_at timestamptz not null default now(),
    quantity_on_hand integer not null check (quantity_on_hand >= 0),
    source text not null check (source in ('production_plan', 'surplus_analysis', 'manual_count')),
    notes text
);

create index if not exists idx_inventory_snapshots_product_captured
    on public.inventory_snapshots (product_id, captured_at desc);
create index if not exists idx_inventory_snapshots_date
    on public.inventory_snapshots (snapshot_date desc);

alter table public.inventory_snapshots enable row level security;

-- The FastAPI service uses a server-only Supabase secret key. Grant the
-- corresponding service_role access while keeping browser roles denied by RLS.
grant usage on schema public to service_role;
grant all privileges on all tables in schema public to service_role;
grant all privileges on all sequences in schema public to service_role;
alter default privileges in schema public grant all on tables to service_role;
alter default privileges in schema public grant all on sequences to service_role;
