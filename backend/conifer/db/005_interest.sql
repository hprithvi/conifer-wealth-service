-- Interest from the public landing page: anonymous visit events, and requests for access.
-- Applied after 004_label_privacy.sql. Safe to run more than once.
--
-- The page has no login, so it writes with the public (anon) key. That key can't read or write
-- either table directly: it can only call the two functions below, which check every value and stop
-- adding rows past an hourly cap. Events never carry an email, IP address or visitor id.

create table if not exists public.landing_events (
    id bigint generated always as identity primary key,
    event text not null,
    audience text not null,
    campaign text not null default '',
    variant text not null default '',
    created_at timestamptz not null default now()
);
create index if not exists landing_events_created on public.landing_events (created_at);

create table if not exists public.access_requests (
    id bigint generated always as identity primary key,
    email text not null unique,
    role text not null,
    note text not null default '',
    audience text not null,
    campaign text not null default '',
    variant text not null default '',
    created_at timestamptz not null default now()
);
create index if not exists access_requests_created on public.access_requests (created_at);

alter table public.landing_events enable row level security;
alter table public.access_requests enable row level security;
revoke all on public.landing_events, public.access_requests from anon, authenticated, public;

-- Shared check for link tags, so a bad link can't put free text (or an email) in the tables.
create or replace function public.valid_link_tags(p_audience text, p_campaign text, p_variant text)
returns boolean
language sql
immutable
set search_path = ''
as $$
  select coalesce(
    p_audience in ('adviser', 'distributor')
    and p_campaign ~ '^([a-z0-9][a-z0-9_-]{0,31})?$'
    and p_variant ~ '^([a-z0-9][a-z0-9_-]{0,31})?$',
    false);
$$;

create or replace function public.record_landing_event(
    p_event text, p_audience text, p_campaign text, p_variant text)
returns void
language plpgsql
security definer
set search_path = ''
as $$
begin
  if p_event is null
     or p_event not in ('page_view', 'sample_report_viewed', 'access_request_clicked', 'access_request_sent')
     or not public.valid_link_tags(p_audience, p_campaign, p_variant) then
    raise exception 'invalid event' using errcode = '22023';
  end if;
  -- Requests are kept for 12 months. Clearing them here means no separate job is needed.
  delete from public.access_requests where created_at < now() - interval '12 months';
  if (select count(*) from public.landing_events where created_at > now() - interval '1 hour') >= 5000 then
    raise exception 'too many events' using errcode = '54000';
  end if;
  insert into public.landing_events (event, audience, campaign, variant)
  values (p_event, p_audience, p_campaign, p_variant);
end;
$$;

-- Asking twice keeps the first request and gives the same answer, so the function never reveals
-- whether an address is already on the list.
create or replace function public.request_access(
    p_email text, p_role text, p_note text, p_audience text, p_campaign text, p_variant text)
returns void
language plpgsql
security definer
set search_path = ''
as $$
declare
  clean_email text := lower(trim(p_email));
  clean_note text := trim(coalesce(p_note, ''));
begin
  if clean_email is null
     or char_length(clean_email) > 254
     or clean_email !~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$'
     or p_role is null
     or p_role not in ('adviser', 'distributor', 'other')
     or char_length(clean_note) > 500
     or not public.valid_link_tags(p_audience, p_campaign, p_variant) then
    raise exception 'invalid request' using errcode = '22023';
  end if;
  if (select count(*) from public.access_requests where created_at > now() - interval '1 hour') >= 200 then
    raise exception 'too many requests' using errcode = '54000';
  end if;
  insert into public.access_requests (email, role, note, audience, campaign, variant)
  values (clean_email, p_role, clean_note, p_audience, p_campaign, p_variant)
  on conflict (email) do nothing;
end;
$$;

revoke all on function public.valid_link_tags(text, text, text) from public, anon, authenticated;
revoke all on function public.record_landing_event(text, text, text, text) from public, anon, authenticated;
revoke all on function public.request_access(text, text, text, text, text, text)
    from public, anon, authenticated;
grant execute on function public.record_landing_event(text, text, text, text) to anon;
grant execute on function public.request_access(text, text, text, text, text, text) to anon;
