# Status

What's in progress right now. Update it when a workstream starts, finishes or gets blocked.
Last updated Dec 21.

| Workstream | State | Owner | Notes |
|---|---|---|---|
| Onboarding docs (this folder, README, AGENTS, SKILLS) | done | product lead | merged to `main` Dec 20 |
| Pilot check server + eval pipeline | integrated | attack and rules / eval | current FastAPI package in `pilot/byp/` |
| [Photo fixer](photo-fixer.md) | online only since Dec 21 | on-device ML / attack and rules | Every fix goes through `/v1/fix`; the phone's own fixer is gone. The app shows the server's progress and fixes photos taken elsewhere without a score. Checked in a browser against made-up answers. Real phones and live providers remain. |
| [Town detail detector](../training/README.md) | trained, not in the app | on-device ML / eval | Found 87 of 98 and 162 of 175 eligible targets across two Open Images reviews. Flagged 0 of 48 and 15 of 480 comparison photos. Separate human labels show more false sign and meter alerts. It could check the clue finder's work on the server. |
| GeoCLIP and business probes | tested locally | eval / attack and rules | Real model and Overture sample tested. Places, Maps and Nano Banana tested using simulated replies. |
| Test photos (sets A and B) | 40 to be taken by Wed evening, DoxBench to be downloaded by an adult | eval owner | Folders and commands: step 1 of the [eval workflow](../pilot/README.md#eval-workflow). Hash of the sealed photos: not there yet, goes here before any tuning |
| Attacker benchmark | commands ready, waits for the photos | eval owner | Tune on our own half with the cheap model, then on Thursday the sealed photos with all of them; manual browser runs |
| Spot-the-edit test | built, waits for photos | product lead | `pilot/eval/spot_the_edit.py`: the page, the picks in Supabase (a migration to apply) and the count. It needs 34 fixed photos of public places and a deploy. |
| Frontend wireframe (Signal-inspired) | in progress | product lead | built with ui-forge-kit; reviewed against `wireframe-review/checklist.md` in project files |
| Accounts, saved photos, screen security (web) | front-end preview | product lead / on-device ML | `#/login`, `#/photos`, `#/settings`. Email-code sign in, saving fixed copies only. No server yet: `ACCOUNT_PREVIEW` keeps everything in the browser. Screen security keeps originals off screen until held; browsers can't block screenshots |
| Research: techniques that lower AI geolocation, plan improvements | starting | product lead | findings will feed `decisions.md` once the owner accepts them |
| Repo layout | settled | all | `web/` (app), `pilot/` (server and eval), `training/` (town detector). See the README |
| Tests on every PR | on | all | `.github/workflows/tests.yml` runs the web, server and detector suites and the build |
| Supabase counts + 7-day photo fingerprints (SQL) | applied to the team Supabase project, checked live | attack and rules owner | `pilot/supabase/migrations/`; Modal secret `byp-supabase` holds `SUPABASE_URL` and `SUPABASE_SECRET_KEY`; the server uses it for the weekly photo limit and daily band counts (`pilot/byp/store.py`), in-memory limiter when unset |
| Mon Dec 21 target for one photo end to end | local test complete | attack and rules + on-device ML | The whole flow in Chrome with fake providers. A live run waits for Gemini credits. |

The day-by-day schedule is in the [team guide](team-guide.md#build-week-schedule); the full task list with owners is in the build plan.
