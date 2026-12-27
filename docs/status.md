# Status

Where things are. Update it when a workstream starts, finishes or gets blocked. Last updated Dec 27.

The app goes live by itself when `web/` changes on `main`. The server only changes when its owner deploys it, so what
is in `main` can be newer than what is live. On Dec 27 the live server still ran `ee65437`, `main` of Dec 23, 4:18 PM Pacific:
`version` in [`/healthz`](api.md#get-healthz) says it. Changes to `pilot/byp/` since then wait for the next deploy.

| Workstream | State | Owner | Notes |
|---|---|---|---|
| [Photo fixer](photo-fixer.md) | live | on-device ML / attack and rules | Every fix goes through `/v1/fix`; the phone's own fixer is gone since Dec 21. The app shows the server's progress and fixes photos taken elsewhere without a score. Ran on 27 real photos in [Thursday's test](thursday.md), and on 37 more in [the second run](second-run.md). The mistakes that showed there are repaired since, but only tried on drawings. |
| [Town detail detector](../training/README.md) | trained, not in the app | on-device ML / eval | Found 87 of 98 and 162 of 175 eligible targets across two Open Images reviews. Flagged 0 of 48 and 15 of 480 comparison photos. Separate human labels show more false sign and meter alerts. It could check the clue finder's work on the server. |
| GeoCLIP and business probes | built, off by default | eval / attack and rules | Real model and Overture sample tested. Places, Maps and Nano Banana tested using simulated replies. |
| Test photos | used on Dec 23 | eval owner | 40 from DoxBench and 40 from Wikimedia Commons, by lot. [The rules](thursday.md) were written first. SHA-256 of the 40 DoxBench names, published on Dec 23 before the first guess: `cc70bc9403b1be4c13c49e2bf36a029dd49f80d30e28272bcd952784fe760dc3`. Of 4,733 photos drawn from Commons, 81 fit the rule. We left out 38 of them before the first guess: 28 aren't a scene outdoors, nine are about people and one is about a home. The first 40 of [the other 43](../pilot/eval/commons_photos.csv) are the test |
| The main test | done on Dec 23 | eval owner | Within 3 miles, as taken, blurred and fixed: 15, 8 and 5 of 15 new photos, and 12, 7 and 7 of 12 from DoxBench. Asked again on Dec 24 about the 15: 15, 6 and 7. [All results](thursday.md#the-results). On Dec 27 [37 more photos](second-run.md): 34, 16 and 16. Left to do: an adult tells the AI's maker what it did with our photos ([why](decisions.md)) |
| Spot-the-edit test | The page is built: 12 pairs with our fix and two with a blur, on the owner's laptop. It has the answers in it, so [one command](../pilot/README.md#can-people-see-the-edit) has to make it again first. Then it waits for the owner's look at the pairs, and for a deploy | product lead | Only photos from Commons, with credits. Made before the repairs of Dec 23, so some edits are easy to spot. |
| Accounts, saved photos, screen security | on, the emails untested | product lead / on-device ML; server: attack and rules owner | `#/login`, `#/photos`, `#/settings`, `pilot/byp/accounts.py`. Email-code log in through Supabase Auth, with limits per device, address and day. [What to set up](api.md#accounts). Saved copies stay in the browser. Screen security keeps originals off screen until held; browsers can't block screenshots |
| Tests on every PR | on | all | `.github/workflows/tests.yml` runs the web, server and detector suites and the build. On a branch without a PR: `gh workflow run tests.yml --ref <branch>` |
| Supabase counts + 7-day photo fingerprints (SQL) | applied to the team Supabase project, checked live | attack and rules owner | `pilot/supabase/migrations/`; Modal secret `byp-supabase` holds `SUPABASE_URL` and `SUPABASE_SECRET_KEY`; the server uses it for the weekly photo limit, daily band counts and the day's calls and dollars (`pilot/byp/store.py`), in-memory limiter when unset |

**Live Supabase project.** On Dec 22 the owner confirmed all three scripts were applied by
hand in the SQL Editor. The project has no migration history table. **Do not rerun these scripts.**
The owner verified row-level security on the tables and that the anonymous role cannot execute the functions.

- `20261220120000_counts_and_fingerprints`
- `20261222020000_spot_the_edit`
- `20261222060000_login_limits` (from PR #61)

**Not applied yet:** `20261223060000_daily_use`. Paste it into the SQL Editor and run it once. The server notices within
a minute, without a new deploy, and writes its first row with the next photo at the latest. Until then the daily budget
starts again with every new container, as it always has, and the server's log says `the daily budget is in memory only`.
**Decide the numbers for the judging days first**: from then on the limit really holds, and 500 calls or $5 are
about 20 to 30 fixes a day for everybody together. [What a judging day costs](environment.md#a-judging-day)

It ran on a Postgres 16 of our own on Dec 23, with the numbers below. Check it on the team's project right afterwards,
too. These lines play two runs of the server on a day long past, and delete them again:

```sql
select v.step, t.calls, t.usd,
  has_function_privilege('anon', 'public.note_daily_use(date, uuid, int, numeric)', 'execute') as open
from (values (1, 'a', 10, 0.5), (2, 'b', 3, 0.25), (3, 'a', 12, 0.6), (4, 'b', 3, 0.25)) as v (step, run, calls, usd),
  public.note_daily_use('2000-01-01', ('00000000-0000-0000-0000-00000000000' || v.run)::uuid, v.calls, v.usd) as t;
delete from public.daily_use where day = '2000-01-01';
```

Each run has to hear what the other one has used: `calls` and `usd` are 0 and 0, then 10 and 0.5, 3 and 0.25, and 12
and 0.6. (22 and 1.1 in the last row would mean that a second report is added to the first.) `open` is false in all four.

**The next deploy** starts the weekly limits of all photos again, once, if the live server has no `BYP_FINGERPRINT_SALT`
of its own: older versions used one that stands in the code. [When that happens again](environment.md#cost-guards)

**Try logging in once** with an address outside the team. Accounts are on since Dec 24 at the latest, and nobody has
noted that the [email sender and templates](api.md#accounts) are ready: Supabase's own sender only writes to members of
the team. If no code arrives, take `BYP_ACCOUNTS` out of `byp-pilot` again until they are.

The day-by-day schedule is in the [team guide](team-guide.md#build-week-schedule); the full task list with owners is in the build plan.
