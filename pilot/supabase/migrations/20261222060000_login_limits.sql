-- Limits for logging in with an emailed code (pilot/byp/accounts.py): how many codes are sent, and how many
-- are tried. One row for each code sent or tried, kept for a day. `key` is a salted HMAC of an email address
-- or of a device's address, never either one itself. The accounts are Supabase Auth's own (auth.users).
--
-- As with the other tables, only the server touches this one, with the service_role key.

create table public.login_attempts (
  id  bigint generated always as identity primary key,
  key text        not null check (key ~ '^[0-9a-f]{64}$'),
  at  timestamptz not null default now()
);

create index login_attempts_key_at on public.login_attempts (key, at);
create index login_attempts_at on public.login_attempts (at);

alter table public.login_attempts enable row level security;
revoke all on table public.login_attempts from anon, authenticated;

-- Takes one of p_limit slots in the last p_window_s seconds (a day at most). False: none left.
-- The advisory lock makes two attempts at once count correctly.
create function public.take_login_slot(p_key text, p_limit int, p_window_s int)
returns boolean
language plpgsql
security invoker
set search_path = ''
as $$
declare
  used int;
begin
  perform pg_advisory_xact_lock(hashtext(p_key));

  delete from public.login_attempts where at <= now() - interval '1 day';

  select count(*) into used
  from public.login_attempts
  where key = p_key and at > now() - make_interval(secs => p_window_s);

  if used >= p_limit then
    return false;
  end if;

  insert into public.login_attempts (key) values (p_key);
  return true;
end;
$$;

grant select, insert, delete on table public.login_attempts to service_role;
grant usage, select on sequence public.login_attempts_id_seq to service_role;
revoke execute on function public.take_login_slot(text, int, int) from public, anon, authenticated;
grant execute on function public.take_login_slot(text, int, int) to service_role;
