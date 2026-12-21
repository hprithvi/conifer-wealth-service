-- Advisers and distributors keep portfolios for their clients.
-- Applied after schema.sql. Safe to run more than once.
--
-- A client is a nickname only: no real name, PAN, email, phone or address is stored.
-- Every row belongs to the logged-in adviser (owner_id = auth.uid()); row-level security
-- hides everyone else's rows. Only the "authenticated" role gets table access; "anon" gets none.

create table if not exists clients (
    id uuid primary key default gen_random_uuid(),
    owner_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
    nickname text not null check (char_length(nickname) between 1 and 40),
    -- Rejects anything shaped like a PAN (ABCDE1234F), so it can't be used as a nickname.
    constraint clients_nickname_not_pan check (upper(nickname) !~ '[A-Z]{5}[0-9]{4}[A-Z]'),
    created_at timestamptz not null default now(),
    unique (owner_id, nickname)
);

alter table portfolios alter column owner_id set default auth.uid();
alter table runs alter column owner_id set default auth.uid();
alter table portfolios add column if not exists client_id uuid references clients (id) on delete cascade;
alter table portfolios drop constraint if exists portfolios_current_needs_client;
-- A client's current portfolio always names the client. Model portfolios may be shared
-- across clients (client_id null) or built for one client.
alter table portfolios add constraint portfolios_current_needs_client
    check (kind <> 'current' or client_id is not null);
create index if not exists portfolios_owner_client on portfolios (owner_id, client_id);

-- Runs remember which model was compared with which portfolio, and the price date used.
alter table runs add column if not exists compared_with uuid references portfolios (id) on delete cascade;
alter table runs add column if not exists prices_as_of date;

alter table clients enable row level security;

drop policy if exists clients_owner on clients;
create policy clients_owner on clients
    using (owner_id = auth.uid()) with check (owner_id = auth.uid());

-- Replaces the policy from schema.sql: a portfolio may only point at the owner's own client.
drop policy if exists portfolios_owner on portfolios;
create policy portfolios_owner on portfolios
    using (owner_id = auth.uid())
    with check (
        owner_id = auth.uid()
        and (client_id is null
             or exists (select 1 from clients c where c.id = client_id and c.owner_id = auth.uid()))
    );

drop policy if exists holdings_owner on holdings;
create policy holdings_owner on holdings
    using (exists (select 1 from portfolios p where p.id = portfolio_id and p.owner_id = auth.uid()))
    with check (exists (select 1 from portfolios p where p.id = portfolio_id and p.owner_id = auth.uid()));

drop policy if exists runs_owner on runs;
create policy runs_owner on runs
    using (owner_id = auth.uid())
    with check (
        owner_id = auth.uid()
        and exists (select 1 from portfolios p where p.id = portfolio_id and p.owner_id = auth.uid())
        and (compared_with is null
             or exists (select 1 from portfolios p where p.id = compared_with and p.owner_id = auth.uid()))
    );

-- Table access: logged-in users only, and row-level security decides which rows.
revoke all on clients, portfolios, holdings, runs from anon;
revoke all on clients, portfolios, holdings, runs from public;
grant select, insert, update, delete on clients, portfolios, holdings, runs to authenticated;
-- Market data is written by the service role only.
revoke all on daily_prices, load_log, quarantine from anon, authenticated;
