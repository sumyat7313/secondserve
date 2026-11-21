-- SecondServe initial Supabase schema.
-- Run this in Supabase SQL Editor before enabling SUPABASE_URL in the API.
-- The API uses the service-role key on the server only; never expose it in Next.js.

create extension if not exists pgcrypto;

create table if not exists public.products (
    id uuid primary key default gen_random_uuid(),
    name text not null unique,
    category text not null default 'bakery',
    selling_price numeric(10,2),
    production_cost numeric(10,2),
    active boolean not null default true,
    created_at timestamptz not null default now(),
    constraint products_nonnegative_prices check (
        (selling_price is null or selling_price >= 0)
        and (production_cost is null or production_cost >= 0)
    )
);

create table if not exists public.sales (
    id uuid primary key default gen_random_uuid(),
    product_id uuid not null references public.products(id) on delete cascade,
    sales_date date not null,
    units_sold integer not null check (units_sold >= 0),
    selling_price numeric(10,2) check (selling_price is null or selling_price >= 0),
    production_cost numeric(10,2) check (production_cost is null or production_cost >= 0),
    promotion boolean not null default false,
    units_produced integer check (units_produced is null or units_produced >= 0),
    opening_stock integer check (opening_stock is null or opening_stock >= 0),
    discarded_units integer check (discarded_units is null or discarded_units >= 0),
    stockout_flag boolean not null default false,
    created_at timestamptz not null default now(),
    unique (product_id, sales_date)
);

create index if not exists idx_sales_date on public.sales (sales_date desc);
create index if not exists idx_sales_product_date on public.sales (product_id, sales_date desc);

create table if not exists public.forecasts (
    id uuid primary key default gen_random_uuid(),
    product_id uuid not null references public.products(id) on delete cascade,
    forecast_date date not null,
    model_name text not null,
    predicted_demand numeric(10,2) not null check (predicted_demand >= 0),
    lower_bound numeric(10,2) not null check (lower_bound >= 0),
    upper_bound numeric(10,2) not null check (upper_bound >= lower_bound),
    training_observations integer not null default 0,
    generated_at timestamptz not null default now(),
    unique (product_id, forecast_date, model_name)
);

create table if not exists public.production_recommendations (
    id uuid primary key default gen_random_uuid(),
    product_id uuid not null references public.products(id) on delete cascade,
    production_date date not null,
    predicted_demand numeric(10,2) not null check (predicted_demand >= 0),
    usable_inventory integer not null default 0 check (usable_inventory >= 0),
    recommended_units integer not null check (recommended_units >= 0),
    underage_cost numeric(10,2),
    overage_cost numeric(10,2),
    status text not null default 'proposed' check (status in ('proposed', 'accepted', 'edited', 'rejected')),
    created_at timestamptz not null default now(),
    unique (product_id, production_date)
);

create table if not exists public.surplus_events (
    id uuid primary key default gen_random_uuid(),
    product_id uuid not null references public.products(id) on delete cascade,
    event_date date not null,
    projected_surplus_units integer not null default 0 check (projected_surplus_units >= 0),
    actual_surplus_units integer check (actual_surplus_units is null or actual_surplus_units >= 0),
    action_taken text check (action_taken in ('markdown', 'redistribution', 'staff_meal', 'discarded', 'none')),
    outcome_units integer check (outcome_units is null or outcome_units >= 0),
    notes text,
    created_at timestamptz not null default now()
);

-- Default-deny browser access. The backend uses SUPABASE_SERVICE_ROLE_KEY, which
-- bypasses RLS. Add authenticated user/tenant ownership and policies before a
-- multi-business production rollout.
alter table public.products enable row level security;
alter table public.sales enable row level security;
alter table public.forecasts enable row level security;
alter table public.production_recommendations enable row level security;
alter table public.surplus_events enable row level security;

-- No anon/authenticated policies are created intentionally in this starter.
