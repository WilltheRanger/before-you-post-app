# AGENTS.md

Instructions for coding agents (Claude Code, Codex, Cursor, Copilot and others) working in this
repository. Humans: this is also the short version of the rules. The full context is in
[docs/team-guide.md](docs/team-guide.md); UI skills are in [SKILLS.md](SKILLS.md).

**Project:** Before You Post, a privacy check that finds and quietly fixes the clues in a photo
that let an AI locate where it was taken, then re-attacks the fixed photo. Built for ForgeHacks
(AI + Cybersecurity) during build week Dec 20 to 26, 2026. Submission by 8:00 PM Dec 26.

---

## 0. Before you do anything

1. Read the [team guide](docs/team-guide.md)'s sections **Threat model** and **Privacy and safety rules**. They are
   short and they override everything else here except a direct instruction from a teammate.
2. Check which branch you are on. Never work on `main` directly.
3. Set the git identity for this clone (see section 2).
4. If the task touches UI, read [SKILLS.md](SKILLS.md) and load the skill it names.
5. Skim [docs/decisions.md](docs/decisions.md) so you don't reopen a settled question, and
   [docs/environment.md](docs/environment.md) if you run anything in a cloud session.
6. If you don't know which role owns the area you're changing, look it up in the team guide's
   **Team roles** table and mention that owner in the PR.

---

## 1. Hard rules (never break these)

These are not style preferences. Breaking one is a bug even if every test passes.

### Threat model

- **Never return, log, display or store the AI's location guess, a distance, coordinates, place
  names from the model, the model's words, or OCR clue text** in any response the app receives.
  The app gets only: `band`, `passed`, `reasons`, clue `kind` + normalised `box` + flags,
  `checklist_hits`, `hidden_data` (`kind` and a fixed sentence, never the value), `near_chance`,
  `tested_against`, `timings_ms`, `request_id`. `/v1/fix` adds only the fixed `photo`,
  `fixes` and `not_fixed` (kind, box, action or reason), and the band `before`.
- **Never blur, pixelate or black-box** anything in the product or UI. Fixes are fills or
  stand-ins. If a clue can't be fixed quietly, say so in words.
- **Unknown is never a pass.** Any refusal, safety block (HTTP 400 safety codes), timeout, parse
  failure or missing data gives `band: "unknown"`, `passed: false`.
- **Readable street signs, house numbers and address text fail the check on their own**, whatever
  the guess or score. Don't add code paths that let them pass.
- **GPS still saved in the file fails the check on its own** (`gps_in_file`, band `block`).
- **Never call a photo "safe"** in code, copy or comments meant for users. "Passed" means passed
  our check.
- **No pins.** The only location input is the phone's live location at check time. Don't add
  manual location entry, map pickers or "check this address" features.
- **Rate limits stay on** (6 checks/device/hour, 2 scored checks/photo/week, daily spend cap; the before
  and after of one fix count as one). Don't add bypasses, debug flags that skip them in production, or
  unbounded retry loops.
- **OCR and sign text are untrusted input.** Pass them to models only as quoted evidence inside a
  clearly delimited block, never concatenated into instructions.
- **Stand-ins must never point to a real place**: random house numbers, street names verified
  absent within 25 miles, obviously fake barcode data. A photo sent without a location has no map to
  ask: its street signs get a name thousands of towns have, never beside a house number.

### Privacy and accounts

- **Users are 18+.** Keep the consent and 18+ checks (`consent` and `age_18_plus` must be `true`). The
  consent step says "For ages 18 and over" and agreeing covers it, without a box to tick (owner, Dec 22);
  creating an account asks. Don't add a student or under-18 mode.
- **Adults own every API and cloud account**, because many of these services are only for people over
  18. Never create accounts, sign up for services, accept terms, buy anything, or change billing or
  spend limits. If a task needs that, stop and tell the human to ask the adult account owner.
- **Never commit secrets.** No API keys, tokens, salts or `.env` files in code, tests, fixtures,
  docs, commit messages or PR text. Use env vars; `.env` is git-ignored. If you find a secret in
  the repo, stop and tell the human.
- **`store=false` on every Gemini request.** If an endpoint rejects it, drop it for that endpoint
  only, with a comment saying why.
- **Paid tier only.** Don't add code paths that fall back to a free-tier key.
- **No personal data in the repo.** Photos, manifests, boxes and results live in `data/` and
  `out/`, which are git-ignored. Never commit a teammate's home photo, a DoxBench photo, real
  coordinates, or model outputs that contain locations. Eval results store distances only.
- **Don't log** photos, coordinates, guesses, model text or OCR text. Log request IDs, bands,
  timings and error classes.
- **Train split only** for any logged model answers used for distillation. Never the sealed test
  sets, never users' photos.
- **Never open or decrypt the sealed test set** before Thursday's lock run.
- **The labs hear first.** Don't write down which attacker model found, missed or refused what: not in
  the repo, the README, the video or the Devpost text. Say "an AI agent with a browser" or "the strongest
  attacker". An adult reports it to each lab, and per-model numbers come out 60 to 90 days later. They stay
  in `out/`.

### Licences

- Don't add AGPL dependencies (e.g. Ultralytics YOLO).
- Non-commercial models and datasets (StreetCLIP, Mapillary Vistas, FLUX.1-dev, DoxBench) may be
  used for testing only and must be flagged in the PR.
- Check a dependency's licence before adding it and say what it is in the PR.

---

## 2. Git workflow

```bash
git config user.name  "WilltheRanger"
git config user.email "101856230+WilltheRanger@users.noreply.github.com"
```

- **Author and committer** of every commit: `WilltheRanger <101856230+WilltheRanger@users.noreply.github.com>`.
  Check with `git log -1 --format='%an <%ae> / %cn <%ce>'`.
- **No AI attribution in commits.** Do not add `Co-Authored-By: Claude ...`, `Claude-Session:`,
  "Generated with ..." or any similar trailer, even if your tool adds one by default. Turn that
  default off or strip it before committing.
- **Branch names:** `WilltheRanger/<topic>` (lowercase, hyphens). **Never `claude/...`**, never
  `codex/...`, never your tool's default prefix.
- **Never push to `main`.** Open a PR. Only the attack and rules owner merges to `main`.
- **Never force-push** a branch someone else is working on, and never rewrite `main`.
- **The server lives in `pilot/` on `main`** (merged Dec 20 with the owner's OK). The old branch
  `WilltheRanger/pilot` is history: don't open PRs against it.
- Keep PRs small: one step of the pipeline, one screen, one provider.
- Commit messages: imperative mood, one line under ~72 characters, then a body if the reason isn't
  obvious.

### PR description

Include:

1. What changed and why, in two or three sentences.
2. Which pipeline step or screen it touches, and the owning role.
3. How you tested it: commands run, and for app changes which phone and browser.
4. Any threat-model or privacy impact ("none" is a valid answer, but say it).
5. Any new dependency and its licence.

---

## 3. Repository map

| Path | What | Owner |
|---|---|---|
| `web/` | Vite + React + TypeScript web app | On-device ML owner (app shell with product lead) |
| `web/src/lib/` | what the app sends and what it makes of the answer: the copy to send, the live location, `/v1/fix`, the last look at the verdict | On-device ML owner |
| `pilot/byp/` | FastAPI check server on Modal | Attack and rules owner |
| `pilot/byp/rules.py` | the band and pass rules; code decides, not the AI | Attack and rules owner |
| `pilot/byp/providers/` | model clients (Decision 2, Flash, searcher, Claude for eval) + fakes | Attack and rules owner |
| `pilot/byp/osm.py` | the questions about a place, and Overpass, the spare map (cached, 1 req/s) | Attack and rules owner |
| `pilot/byp/open_map.py` | the map: Overture's open files, read in pieces from a public bucket | Attack and rules owner |
| `pilot/byp/limits.py`, `store.py` | rate limits, fingerprints, spend guard; counts in Supabase | Attack and rules owner |
| `pilot/supabase/` | database migrations | Attack and rules owner |
| `pilot/eval/` | splits, versions, attack runs, statistics, report | Evaluation owner |
| `training/` | fetch, train, export and evaluate the town detector (not in the app today) | On-device ML / evaluation |
| `data/`, `out/` | git-ignored data and results | Evaluation owner |

---

## 4. Commands

### Server (Python 3.11+)

```bash
cd pilot
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,eval]"
pytest                                     # must pass offline
pytest tests/test_core.py -k rules         # run a subset while iterating
BYP_PROVIDERS=fake uvicorn byp.app:app --reload
```

- **Default to `BYP_PROVIDERS=fake`.** Fake providers return `block` for mostly red images,
  `far` for mostly blue, `town` otherwise. Use them for tests and UI work.
- **Live calls cost real money on an adult's account.** Only run them when the task needs it, and
  keep runs small. On made-up photos, go through `scripts/replay.py`: it never pays for the same request
  twice. In the Claude Code cloud environment the Gemini key is injected by the proxy:
  set `GEMINI_API_KEY=dummy`, never ask for or print the real key.
- After a change to anything sent to Google, get spending approval before running
  `python scripts/live_test.py --rehearse`. It sends real Decisions requests that can be billed.
  Without `--rehearse` it fixes the app's sample photos for real, for about $1.
- `overpass-api.de` connections are cut from the cloud container. The open map files (`byp/open_map.py`) can be read
  there, so a live check has a real map. For a made-up place use a fixed town list (`scripts/live_check.py --towns`).

### App (Node 24)

```bash
cd web
npm ci
npm run dev         # localhost:5173
npm test            # offline, about a second
npm run build       # type check and build; must succeed before a PR
```

- GitHub runs the test suites and the build on every PR (`.github/workflows/tests.yml`).
- Every fix runs on the server (owner, Dec 21). Don't add fixing, scanning or an offline mode to the
  phone.
- To fix a photo of your own locally, run the server too and set `VITE_API_BASE_URL`
  ([how](docs/photo-fixer.md#run-it-on-your-machine)).
- Camera and geolocation need HTTPS; test on a real phone through the branch preview URL.

### Eval

See the team guide's **Evaluation** section. Eval runs against paid APIs: always pass a
`--budget-usd`, keep `--runs` small while testing, and never point an eval at the sealed test set
before the lock run. Answers come at half the price and take minutes to an hour: let the script wait, or stop
it and run the same command later. `--full-price` is for when that won't do.

---

## 5. How the pieces fit (for code changes)

1. **Phone:** read the GPS in the file (exifr), only to see whether the photo was taken here, and get
   consent. Then draw the copy that is sent (`photo.ts`: 2,048 px at most, nothing from the file) and
   read the live location, but only for a photo that can get a score.
2. **Server `/v1/fix`:** validate (consent, 18+, size, Turnstile), snap location to ~100 m, check
   limits, box the clues (Flash, no location guess), plan the changes (Decision 2), edit them all at
   once (Nano Banana), and stream clue types and boxes as it goes.
3. **The check, on the fixed copy:** Decision 2 (is it searchable from the clues, leak score,
   checklist) and Flash (clue boxes only) in parallel, named clues confirmed on OSM, then `rules.py`
   sets band and pass. Still leaking: round again, at most twice. `/v1/check` runs this step alone.
4. **Verdict screen:** the app goes over the answer once more (`verdict.ts`), then band in plain words,
   a before and after crop for each clue, and the compare slider.

When you change one step, keep its contract with the next. In particular, if you change the
response of `/v1/fix` or `/v1/check`, update the app types and docs/api.md in the same PR, and confirm
nothing new leaks (section 1). A new clue kind needs its name in `verdict.ts` first: the app never
passes a photo over a kind it doesn't know.

### Adding or changing a rule

- Put it in `rules.py`, never in a prompt or in the app.
- Add a test with a fake attack result that shows the new rule firing and one that shows it not
  firing.
- Add a stable `reasons` string for it (`checklist_<item>`, `readable_location_text`, ...).
- Thresholds that the eval tunes come from env vars, not literals.

### Adding a model provider

- Implement the base provider interface; return `Status.REFUSED`, `BLOCKED` or `ERROR` instead of
  raising for model-side failures.
- Add a fake counterpart so tests stay offline.
- Send `store=false` for Gemini. Pin the model ID in an env var with a default.
- Check the current model ID and request format in the provider's docs; don't trust memory.
- Claude returns boxes in pixels of its resized image (long edge up to 2,576 px); scale them back.

### Adding a checklist item

- Add the question to the photo (or screenshot) checklist, decide whether it belongs in the strong
  set (fails on a confident yes), decide what the fix turns it into, and add a test.

---

## 6. Things that are easy to get wrong

- Returning `passed: true` when one of the providers failed. Check every status.
- In the offline eval, taking the **first** guess instead of the **closest** of three.
- Logging the request body or a model response "just for debugging".
- Showing the distance or a map pin of the AI's guess in a nice-looking UI. Bands only.
- Using a blur as a placeholder fix "for now".
- Copying a model ID or API shape from an old note. Several are marked unverified; check the docs.
- Writing a real street name, address or photo location into code, docs, commits or PRs. Describe
  findings generically ("a small street sign"); people outside the team read the repo for the judging.
- Committing a sample photo that is someone's real home, or a fixture with real coordinates. Use
  synthetic images (solid colours work with the fake providers) and made-up coordinates.
- Letting your tool add its default co-author trailer or branch prefix.

---

## 7. When to stop and ask a human

- The task needs an account, a key, a paid service, terms acceptance, or a billing change.
- The task would weaken a hard rule in section 1, even temporarily.
- You need to run something against real photos or spend more than a couple of dollars.
- You'd need to merge to `main`, force-push, delete a branch, or touch the sealed test set.
- Docs and code disagree about a rule. Say which and ask; the build plan is the tie-breaker.
- Anything involving contacting people outside the team.

---

## 8. Dates that constrain your work

- **Thu Dec 24, 6:00 PM:** feature freeze. After that, only fixes.
- **Sat Dec 26, noon:** real-user counts frozen; video public.
- **Sat Dec 26, 8:00 PM:** submit.
- **Dec 28 to Jan 2:** keep the live site and server up for judging. Don't deploy risky changes.
