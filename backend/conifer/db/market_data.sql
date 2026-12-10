-- Market data loaded daily by conifer.pipeline (Postgres, Supabase Mumbai region).
-- Public market prices, not user data: no personal information. Only the service role writes;
-- row-level security with no policies blocks the anon and authenticated roles entirely.

create table if not exists daily_prices (
    source text not null,           -- amfi_nav | nse_bhav | nse_index
    instrument text not null,       -- ISIN, NSE symbol or index name
    trade_date date not null,
    close double precision not null check (close > 0),
    div_yield double precision,     -- indices only
    loaded_at timestamptz not null default now(),
    primary key (source, instrument, trade_date)
);
create index if not exists daily_prices_instrument on daily_prices (instrument, trade_date);

-- One row per source and date: what happened the last time we tried.
create table if not exists load_log (
    source text not null,
    trade_date date not null,
    status text not null check (status in ('ok', 'pending', 'failed', 'quarantined', 'gave_up')),
    rows_loaded int not null default 0,
    runs int not null default 0,          -- scheduled runs that tried this date
    message text not null default '',
    updated_at timestamptz not null default now(),
    primary key (source, trade_date)
);

-- Files that failed validation. The file itself is not kept here, only its fingerprint.
create table if not exists quarantine (
    source text not null,
    trade_date date not null,
    received_at timestamptz not null default now(),
    sha256 text not null,
    size_bytes int not null,
    reasons text not null,
    primary key (source, trade_date, sha256)
);

alter table daily_prices enable row level security;
alter table load_log enable row level security;
alter table quarantine enable row level security;
