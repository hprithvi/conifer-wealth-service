-- One fixed simulation seed per login account, made on first use and never shown or editable.
-- Users can't read or write the table directly; they can only ask for their own seed.

create table if not exists public.user_settings (
  user_id uuid primary key references auth.users (id) on delete cascade,
  simulation_seed bigint not null check (simulation_seed between 0 and 4294967295),
  created_at timestamptz not null default now()
);
alter table public.user_settings enable row level security;
revoke all on public.user_settings from anon, authenticated, public;

create or replace function public.my_simulation_seed() returns bigint
language plpgsql
security definer
set search_path = ''
as $$
declare
  uid uuid := auth.uid();
  s bigint;
begin
  if uid is null then
    raise exception 'not logged in' using errcode = '42501';
  end if;
  insert into public.user_settings (user_id, simulation_seed)
  values (uid, floor(random() * 4294967296)::bigint)
  on conflict (user_id) do nothing;
  select simulation_seed into s from public.user_settings where user_id = uid;
  return s;
end;
$$;

revoke all on function public.my_simulation_seed() from public, anon;
grant execute on function public.my_simulation_seed() to authenticated;
