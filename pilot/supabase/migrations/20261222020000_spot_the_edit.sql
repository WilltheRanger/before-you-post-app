-- The spot-the-edit test (pilot/eval/spot_the_edit.py): adults see a photo and the copy we edited, and pick
-- the edited one. One row for each pick, because the result's interval needs to know which picks came from the
-- same person and which from the same pair. Nothing about the person: `test` is a random number that the page
-- makes for one go. When the test is over and counted: drop table public.spot_picks cascade;
--
-- As with the other tables, only the server touches this one, with the service_role key.

create table public.spot_picks (
  test     uuid     not null,
  pair     text     not null check (pair ~ '^[0-9a-f]{6}$'),
  correct  boolean  not null,
  seconds  smallint not null check (seconds between 0 and 3600),
  day      date     not null default (now() at time zone 'utc')::date,
  primary key (test, pair)
);

alter table public.spot_picks enable row level security;
revoke all on table public.spot_picks from anon, authenticated;

-- Keeps the picks of one person. The page hands a pick in again when it didn't hear back, and that copy
-- changes nothing.
create function public.save_spot_picks(p_test uuid, p_picks jsonb)
returns void
language sql
security invoker
set search_path = ''
as $$
  insert into public.spot_picks (test, pair, correct, seconds)
  select p_test, p.pair, p."right", p.seconds
  from jsonb_to_recordset(p_picks) as p(pair text, "right" boolean, seconds smallint)
  on conflict do nothing;
$$;

grant select, insert, delete on table public.spot_picks to service_role;
revoke execute on function public.save_spot_picks(uuid, jsonb) from public, anon, authenticated;
grant execute on function public.save_spot_picks(uuid, jsonb) to service_role;
