-- Before You Post: the only data the server keeps (README "Data" and "Counts").
--   1. check_counts:       how many checks ended in each band, per UTC day. No per-check rows.
--   2. photo_fingerprints: salted photo fingerprints, kept 7 days, for the
--                          "2 scored checks per photo per week" limit (moves out of
--                          pilot/byp/limits.py's in-memory limiter).
-- Nothing else: no photos, locations, guesses, distances, model text or OCR text.
--
-- Only the server touches these, with the service_role key (env var, never in code).
-- RLS is on with no policies, and anon/authenticated get no grants, so the public
-- app key can't read or write anything here.

-- 1. Counts --------------------------------------------------------------------

create table public.check_counts (
  day        date    not null,
  band       text    not null check (band in ('block', 'town', 'far', 'unknown')),
  passed     boolean not null,
  after_fix  boolean not null,          -- false = first check, true = re-check of a fixed photo
  n          bigint  not null default 0 check (n >= 0),
  primary key (day, band, passed, after_fix),
  -- A pass needs the closest guess beyond the margin, so only 'far' can pass.
  -- 'unknown' is never a pass.
  constraint pass_only_when_far check (not passed or band = 'far')
);

alter table public.check_counts enable row level security;
revoke all on table public.check_counts from anon, authenticated;

-- Adds one check to today's count. Called once per finished check.
create function public.count_check(p_band text, p_passed boolean, p_after_fix boolean)
returns void
language sql
security invoker
set search_path = ''
as $$
  insert into public.check_counts (day, band, passed, after_fix, n)
  values ((now() at time zone 'utc')::date, p_band, p_passed, p_after_fix, 1)
  on conflict (day, band, passed, after_fix)
  do update set n = public.check_counts.n + 1;
$$;

-- 2. Photo fingerprints (7-day rate limit) --------------------------------------

create table public.photo_fingerprints (
  id       bigint generated always as identity primary key,
  -- HMAC-SHA256 of the perceptual hash with BYP_FINGERPRINT_SALT, as 64 hex chars.
  -- The format check stops anything else (a raw hash, a file name) being stored.
  fp       text        not null check (fp ~ '^[0-9a-f]{64}$'),
  seen_at  timestamptz not null default now()
);

create index photo_fingerprints_fp_seen_at on public.photo_fingerprints (fp, seen_at);
create index photo_fingerprints_seen_at on public.photo_fingerprints (seen_at);

alter table public.photo_fingerprints enable row level security;
revoke all on table public.photo_fingerprints from anon, authenticated;

-- Deletes fingerprints older than 7 days, then takes a scored-check slot for this
-- photo if it has fewer than p_limit in the last 7 days.
-- Returns true if the check may run, false if the photo hit its weekly limit.
-- The advisory lock makes two checks of the same photo at once count correctly.
create function public.take_photo_slot(p_fp text, p_limit int default 2)
returns boolean
language plpgsql
security invoker
set search_path = ''
as $$
declare
  used int;
begin
  perform pg_advisory_xact_lock(hashtext(p_fp));

  delete from public.photo_fingerprints
  where seen_at <= now() - interval '7 days';

  select count(*) into used
  from public.photo_fingerprints
  where fp = p_fp;

  if used >= p_limit then
    return false;
  end if;

  insert into public.photo_fingerprints (fp) values (p_fp);
  return true;
end;
$$;

-- The server (service_role) gets explicit table rights, so this works whether or not the
-- project's "grant API access to new tables automatically" setting is on.
grant select, insert, update, delete on table public.check_counts, public.photo_fingerprints to service_role;
grant usage, select on sequence public.photo_fingerprints_id_seq to service_role;

-- Only the server (service_role) may call these RPCs.
revoke execute on function public.count_check(text, boolean, boolean) from public, anon, authenticated;
revoke execute on function public.take_photo_slot(text, int) from public, anon, authenticated;
grant execute on function public.count_check(text, boolean, boolean) to service_role;
grant execute on function public.take_photo_slot(text, int) to service_role;
