-- Conifer schema (Postgres, Supabase Mumbai region).
-- Row-level security restricts every table to the owning user. No PAN, address or phone is stored.

create table if not exists portfolios (
    id uuid primary key default gen_random_uuid(),
    owner_id uuid not null references auth.users (id) on delete cascade,
    label text not null check (char_length(label) between 1 and 80),
    kind text not null check (kind in ('current', 'model')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists holdings (
    portfolio_id uuid not null references portfolios (id) on delete cascade,
    isin text not null check (isin ~ '^IN[A-Z0-9]{10}$'),
    weight numeric(9, 8) not null check (weight > 0 and weight <= 1),
    primary key (portfolio_id, isin)
);

-- Every simulation run, with its seed, so any report can be reproduced exactly.
create table if not exists runs (
    id uuid primary key default gen_random_uuid(),
    owner_id uuid not null references auth.users (id) on delete cascade,
    portfolio_id uuid not null references portfolios (id) on delete cascade,
    horizon_months int not null check (horizon_months between 1 and 60),
    simulations int not null,
    block_days int not null,
    seed bigint not null,
    history_start date not null,
    history_end date not null,
    engine_version text not null,
    created_at timestamptz not null default now()
);

alter table portfolios enable row level security;
alter table holdings enable row level security;
alter table runs enable row level security;

create policy portfolios_owner on portfolios
    using (owner_id = auth.uid()) with check (owner_id = auth.uid());
create policy holdings_owner on holdings
    using (exists (select 1 from portfolios p where p.id = portfolio_id and p.owner_id = auth.uid()));
create policy runs_owner on runs
    using (owner_id = auth.uid()) with check (owner_id = auth.uid());
