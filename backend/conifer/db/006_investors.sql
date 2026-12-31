-- The landing page for investors: lets its visits and access requests through the same two checks.
-- Applied after 005_interest.sql. Safe to run more than once. It only adds allowed values, so an
-- adviser version of the app can keep using the same database. "create or replace" keeps the
-- functions' owner and grants.

create or replace function public.valid_link_tags(p_audience text, p_campaign text, p_variant text)
returns boolean
language sql
immutable
set search_path = ''
as $$
  select coalesce(
    p_audience in ('adviser', 'distributor', 'investor')
    and p_campaign ~ '^([a-z0-9][a-z0-9_-]{0,31})?$'
    and p_variant ~ '^([a-z0-9][a-z0-9_-]{0,31})?$',
    false);
$$;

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
     or p_role not in ('adviser', 'distributor', 'investor', 'assisted', 'other')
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
