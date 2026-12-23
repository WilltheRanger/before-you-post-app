# Status

What's in progress right now. Update it when a workstream starts, finishes or gets blocked.
Last updated Dec 23.

| Workstream | State | Owner | Notes |
|---|---|---|---|
| Onboarding docs (this folder, README, AGENTS, SKILLS) | done | product lead | merged to `main` Dec 20 |
| Pilot check server + eval pipeline | integrated | attack and rules / eval | current FastAPI package in `pilot/byp/` |
| [Photo fixer](photo-fixer.md) | online only since Dec 21 | on-device ML / attack and rules | Every fix goes through `/v1/fix`; the phone's own fixer is gone. The app shows the server's progress and fixes photos taken elsewhere without a score. Checked in a browser against made-up answers. Real phones and live providers remain. |
| [Town detail detector](../training/README.md) | trained, not in the app | on-device ML / eval | Found 87 of 98 and 162 of 175 eligible targets across two Open Images reviews. Flagged 0 of 48 and 15 of 480 comparison photos. Separate human labels show more false sign and meter alerts. It could check the clue finder's work on the server. |
| GeoCLIP and business probes | tested locally | eval / attack and rules | Real model and Overture sample tested. Places, Maps and Nano Banana tested using simulated replies. |
| Test photos | Drawn and sealed | eval owner | 40 from DoxBench and 40 from Wikimedia Commons, by lot. [The rules](thursday.md) were written first. SHA-256 of the 40 DoxBench names, published on Dec 23 before the first guess: `cc70bc9403b1be4c13c49e2bf36a029dd49f80d30e28272bcd952784fe760dc3`. Of 4,733 photos drawn from Commons, 81 fit the rule. We left out 38 of them before the first guess: 28 aren't a scene outdoors, nine are about people and one is about a home. The first 40 of [the other 43](../pilot/eval/commons_photos.csv) are the test |
| Attacker benchmark | done on Dec 23 | eval owner | Within 3 miles, as taken, blurred and fixed: 15, 8 and 5 of 15 new photos, and 12, 7 and 7 of 12 from DoxBench. [All results](thursday.md#the-results). Left to do: an adult tells the AI's maker what it did with our photos ([why](decisions.md)) |
| Spot-the-edit test | The page is built: 12 pairs with our fix and two with a blur, on the owner's laptop. Waits for the owner's look at them, and then for a deploy | product lead | Only photos from Commons, with credits. Made before the repairs of Dec 23, so some edits are easy to spot. |
| Frontend wireframe (Signal-inspired) | in progress | product lead | built with ui-forge-kit; reviewed against `wireframe-review/checklist.md` in project files |
| Accounts, saved photos, screen security | built, off until it is set up | product lead / on-device ML; server: attack and rules owner | `#/login`, `#/photos`, `#/settings`, `pilot/byp/accounts.py`. Email-code log in through Supabase Auth, with limits per device, address and day. [What to set up](api.md#accounts). Saved copies stay in the browser. Screen security keeps originals off screen until held; browsers can't block screenshots |
| Research: techniques that lower AI geolocation, plan improvements | starting | product lead | findings will feed `decisions.md` once the owner accepts them |
| Repo layout | settled | all | `web/` (app), `pilot/` (server and eval), `training/` (town detector). See the README |
| Tests on every PR | on | all | `.github/workflows/tests.yml` runs the web, server and detector suites and the build |
| Supabase counts + 7-day photo fingerprints (SQL) | applied to the team Supabase project, checked live | attack and rules owner | `pilot/supabase/migrations/`; Modal secret `byp-supabase` holds `SUPABASE_URL` and `SUPABASE_SECRET_KEY`; the server uses it for the weekly photo limit, daily band counts and the day's calls and dollars (`pilot/byp/store.py`), in-memory limiter when unset |
| Mon Dec 21 target for one photo end to end | local test complete | attack and rules + on-device ML | The whole flow in Chrome with fake providers. The separate real-export trial awaits a consented original, available Gemini credit and confirmation that request logging is off. |

**Live Supabase project.** On Dec 22 the owner confirmed all three scripts were applied by
hand in the SQL Editor. The project has no migration history table. **Do not rerun these scripts.**
The owner verified row-level security on the tables and that the anonymous role cannot execute the functions.

- `20261220120000_counts_and_fingerprints`
- `20261222020000_spot_the_edit`
- `20261222060000_login_limits` (from PR #61)

**Not applied yet:** `20261223060000_daily_use`. Paste it into the SQL Editor and run it once. The server notices within
a minute, without a new deploy, and writes its first row with the next photo. Until then the daily budget starts again
with every new container, as it always has, and the server's log says `the daily budget is in memory only`.
**Decide the numbers for the judging days first**: from then on the limit really holds, and 500 calls or $5 are
about 20 to 30 fixes a day for everybody together (`BYP_GEMINI_DAILY_MAX`, `BYP_DAILY_SPEND_LIMIT_USD`).

**Dec 22 rollout.** Cloudflare Pages published the web updates from PRs #60 and #61. Login stays off
until the email sender and templates are ready. The Modal owner handles the separate backend deploy
for the photo fixes in PR #62.

The day-by-day schedule is in the [team guide](team-guide.md#build-week-schedule); the full task list with owners is in the build plan.
