-- The day's paid model calls and dollars (pilot/byp/limits.py), so that the daily limits still hold when the server
-- has stopped and started again. One row for each run of the server on a day (UTC). `run` is a random number that it
-- makes up when it starts. Nothing about a photo, a place or a person. What a day cost:
--   select day, sum(calls) as calls, sum(usd) as usd from public.daily_use group by day order by day desc;
--
-- As with the other tables, only the server touches this one, with the service_role key.

create table public.daily_use (
  day    date           not null,
  run    uuid           not null,
  calls  int            not null check (calls >= 0),
  usd    numeric(10, 4) not null check (usd >= 0),
  primary key (day, run)
);

alter table public.daily_use enable row level security;
revoke all on table public.daily_use from anon, authenticated;

-- Keeps what one run has used so far that day, with what it has set aside for the requests it is serving, and
-- returns what all the others have. These are totals, so a figure that arrives twice counts once.
-- The advisory lock makes two runs at once see each other.
create function public.note_daily_use(p_day date, p_run uuid, p_calls int, p_usd numeric)
returns table (calls bigint, usd numeric)
language sql
security invoker
set search_path = ''
as $$
  select pg_advisory_xact_lock(hashtext('daily_use'));

  insert into public.daily_use (day, run, calls, usd)
  values (p_day, p_run, p_calls, p_usd)
  on conflict (day, run) do update set calls = excluded.calls, usd = excluded.usd;

  select coalesce(sum(u.calls), 0), coalesce(sum(u.usd), 0)
  from public.daily_use as u
  where u.day = p_day and u.run <> p_run;
$$;

grant select, insert, update on table public.daily_use to service_role;
revoke execute on function public.note_daily_use(date, uuid, int, numeric) from public, anon, authenticated;
grant execute on function public.note_daily_use(date, uuid, int, numeric) to service_role;
