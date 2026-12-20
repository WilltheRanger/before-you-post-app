# Status

What's in progress right now. Update it when a workstream starts, finishes or gets blocked.
Last updated: Dec 20 (kickoff).

| Workstream | State | Owner | Notes |
|---|---|---|---|
| Onboarding docs (this folder, README, AGENTS, SKILLS) | done | product lead | merged to `main` Dec 20 |
| Pilot check server + eval pipeline | done, reference only | attack and rules / eval | branch `WilltheRanger/pilot`, draft PR #2; not merged |
| Fix step, `/v1/fix` and [API doc](api.md) | works offline, not tried on real photos | attack and rules / on-device ML | branch `h1matthew`, in `pilot/`; written before the Dec 20 kickoff, so reference only |
| Attacker benchmark | in progress | eval owner | set B versions, cheap models, then Opus 5.5 and Gemini 3.1 Pro batches; manual Opus browser runs |
| Frontend wireframe (Signal-inspired) | in progress | product lead | built with ui-forge-kit; reviewed against `wireframe-review/checklist.md` in project files |
| Research: techniques that lower AI geolocation, plan improvements | starting | product lead | findings will feed `decisions.md` once the owner accepts them |
| Repo layout (`app/`, `server/`, `eval/`, `gpu/`) | to agree in the first hour | all | update the README tree when it lands |
| Supabase counts + 7-day photo fingerprints (SQL) | drafted, not applied | attack and rules owner | branch `WilltheRanger/supabase-counts`, `server/supabase/migrations/`; passes local Postgres 17 checks with Supabase-like roles, not yet run on a real Supabase project; `limits.py` not wired to it yet |
| Mon Dec 21 target: one photo end to end | not started | attack and rules + on-device ML | scan, LaMa fill, Flash attack, OSM check, band |

The day-by-day schedule is in the root README; the full task list with owners is in the build plan.
