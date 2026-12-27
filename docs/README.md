# docs/

Deeper notes for teammates and their coding agents. Start with [team-guide.md](team-guide.md),
[AGENTS.md](../AGENTS.md) and [SKILLS.md](../SKILLS.md); come here for
what has already been decided, what we have measured, and how the environment behaves.

| File | Read it when |
|---|---|
| [team-guide.md](team-guide.md) | first: the product, the threat model, privacy rules, roles, schedule, conventions |
| [decisions.md](decisions.md) | before proposing a change to scope, models, rules or the UI; settled questions and open ones |
| [api.md](api.md) | before wiring the app to the server; fields, responses and fake mode |
| [made-up-names.md](made-up-names.md) | to see what a made-up street name still says about you, and how we measured it |
| [SECURITY.md](../SECURITY.md) | to see how we tried to break it ourselves, what worked, and what is still open |
| [built-with-agents.md](built-with-agents.md) | to see how several AI agents built this at once, what they caught in each other's work, and what went wrong |
| [thursday.md](thursday.md) and [second-run.md](second-run.md) | to see the rules and all results of our two tests against a strong AI |
| [photo-fixer.md](photo-fixer.md) | to see what happens to a photo, run the app with the server, or connect optional providers |
| [live-testing.md](live-testing.md) | before touching the attacker, rules or thresholds; what real API runs showed |
| [environment.md](environment.md) | before running anything in a Claude Code cloud session or against live APIs |
| [status.md](status.md) | at the start of a work session; what's in progress and who owns it |

## Keeping these current

- Add a line to `decisions.md` when the product lead settles something. Date it and say who decided.
- Add measured results to `live-testing.md` with the date, model, setting and outcome. Distances
  and bands only: **no street names, addresses, coordinates or photos** (people outside the team
  read the repo for the judging).
- Update `status.md` when a workstream starts, finishes or gets blocked.
- Agents: if you learn something a teammate would otherwise have to rediscover (a quirk, a failed
  approach, a confirmed model ID), add it here in the same PR.
