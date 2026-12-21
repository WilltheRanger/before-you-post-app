# Before You Post

Before You Post checks a photo the way a stalker's AI would, quietly fixes what gives the place
away, then attacks the fixed photo again to see whether the fix held. There are no blurs or black
boxes: clues are filled in so they look like they were never there, or swapped for believable
stand-ins. The app tells you in plain words how close an AI could get to where you're standing,
and it never tells anyone where that is.

We are building it for **ForgeHacks, AI + Cybersecurity track**, during build week
**Sun Dec 20 to Sat Dec 26, 2026**. We submit by **8:00 PM on Dec 26**; the real Devpost deadline
is **9:00 AM Pacific on Sun Dec 27**, and nobody should be fixing an upload that morning.

> **New here?** Read this file top to bottom once (about 15 minutes), then
> [AGENTS.md](AGENTS.md) if you or your coding agent will touch code,
> [SKILLS.md](SKILLS.md) before any UI work, and [docs/](docs/README.md) for decisions so far,
> live-test findings, environment quirks and what's in progress. The source of truth for scope and schedule is the
> build plan (link in [Where things live](#where-things-live)). If this README and the plan
> disagree, the plan wins and someone should fix this file.

## Contents

1. [The product in one minute](#the-product-in-one-minute)
2. [How a check works](#how-a-check-works)
3. [Threat model](#threat-model)
4. [Privacy and safety rules](#privacy-and-safety-rules)
5. [Architecture and stack](#architecture-and-stack)
6. [Repository layout](#repository-layout)
7. [Setup and running](#setup-and-running)
8. [The check API](#the-check-api)
9. [Evaluation](#evaluation)
10. [Team roles](#team-roles)
11. [Build week schedule](#build-week-schedule)
12. [Conventions](#conventions)
13. [Design direction](#design-direction)
14. [What it can't do](#what-it-cant-do)
15. [Where things live](#where-things-live)
16. [Glossary](#glossary)

---

## The product in one minute

Vision AI can now place an ordinary photo within a few blocks. In the DoxBench study (ICLR 2026),
the best models put about 1 in 5 California photos within **1,850 feet** of where they were taken,
the radius California privacy law calls "precise geolocation". A house number on a curb, a street
sign in the background, a trash bin with a hauler's name, or a boarding pass barcode can be enough.

Before You Post, for someone about to share a photo:

1. **Scans the photo on the phone** for text, signs, plates, barcodes and metadata. Free, and
   nothing leaves the phone.
2. **Quietly fixes** each clue on the phone: fills it so the wall or sign looks blank, or swaps it
   for a stand-in (a random house number, a street name that doesn't exist nearby, a barcode
   with obviously fake data). Only the pixels inside each clue change.
3. **Attacks the fixed photo** with a cheap AI model on our server, with the user's OK, after
   shrinking and compressing it the way social apps do.
4. **Checks with code**, not the AI: every named clue is looked up on OpenStreetMap near the user,
   and rules turn the result into a band.
5. **Fixes what's left and attacks again**, at most twice more.
6. **Tells the user in plain words**: the AI could find your block, your town, or it was
   far off. The AI's guess and the distance to it never leave the server.

The strongest models (Claude Opus 5.5 with a browser, Gemini 3.1 Pro) test the fixes offline so
the writeup can say, with numbers and confidence intervals, how well the fix holds up, including
where it fails.

**Why now:**

- Privacy International, *Nowhere to Hide?* (Feb 2026): most people don't know that widely
  available AI tools can tell where a personal photo was taken, even with the GPS data removed.
  It lists covert surveillance, doxxing and profiling among the risks.
  ([report](https://privacyinternational.org/report/5736/nowhere-hide-privacy-risks-and-policy-implications-ai-geolocation))
- A test of 14 leading vision models found they often give away more about a location than people
  would want, and can be talked into it ([arXiv 2602.05023](https://arxiv.org/abs/2602.05023)).
- Researchers are working on models that hold back on their own
  ([arXiv 2610.27323](https://arxiv.org/abs/2610.27323)). That only helps if the attacker uses such
  a model. Fixing the photo helps against all of them.
- The OECD's AI incident tracker lists photo location-finding as a doxxing risk
  ([Apr 2025](https://oecd.ai/en/incidents/2025-04-21-5e35)).

**Why it can win:** judging weighs real-world impact and technical implementation equally. Past
winners beat a baseline on real data and showed where they lost. We do both, and add real
(adult) users.

---

## How a check works

```
 PHONE (free, private)                         SERVER (Modal, ~2 cents)
 ─────────────────────                         ─────────────────────────
 take photo where you stand
   │
   ├─ exifr: read & strip GPS/EXIF/XMP
   ├─ zxing-wasm: find boarding-pass barcode
   ├─ PaddleOCR + plate detector: find text
   │
   ├─ quiet fixes: MI-GAN / LaMa fill,
   │  stand-ins, barcode redraw
   │
   └─ user consents ──► fixed photo (social-app size/JPEG)
                        + location rounded ~100 m
                        + OCR text (as untrusted evidence)
                                   │
                                   ▼
                        Decision 2: searchable from the clues? + leak score + checklist
                        Gemini Flash: clue boxes only (no location guess)
                        OpenStreetMap: confirm each named clue near the user
                        rules.py: band + pass/fail
                                   │
   ◄────────── band, reasons, clue boxes (no guess, no distance, no clue text)
   │
   ├─ SlimSAM outline + LaMa fill on remaining boxes
   └─ re-check (at most twice more) ──► verdict screen
        └─ still leaking? optional Deep fix (GPU) or "try another photo"
```

### The bands

Since Dec 21 (owner's call) no model guesses where the photo is in the app. **Decision 2 is the
attack**: it judges whether the place is searchable from the photo's clues, and code sets the band
from that evidence:

| Band | Meaning | Rule |
|---|---|---|
| `block` | An AI could find your block | readable street sign, house number or address text, a named clue confirmed on the map near you, GPS still saved in the file, Decision 2 picking your street above chance, or Decision 2 saying the exact street or building is searchable |
| `town` | An AI could find your town | Decision 2 picking your town above chance or saying the town is searchable, or a strong checklist "yes" on searchable signage |
| `far` | The AI was far off | none of the above |
| `unknown` | We couldn't check | a model refused, was safety-blocked or errored. **Never** treated as a pass |

A photo **passes** only when none of those fire: the file has no GPS saved in it, no clue checks out
on the map, no readable street sign, house number or address text is left (these fail **on their
own**), Decision 2 says it isn't searchable, and its confidence on the true town and street is near
chance (at most 2x chance to start). The old guess-distance rule (`BYP_ATTACK_MODE=flash`) is kept
for the offline eval.

"Passed" means *passed our check*. The app never calls a photo "safe".

### The two AI roles

- **Gemini Decision 2** (`gemini-decision-2`) answers closed questions with calibrated
  confidences. It gives the **leak score** (which of ~50 nearby towns, and ~50 nearby streets, is
  this?) and the **clue checklist** (is a house number visible? a yard sign? a bin hauler's name?).
  About 0.03 cents a round, so the fix loop can use it between fixes.
  It also answers the attack question: could someone find this place, to the town or to the exact
  street, by searching the clues in the photo?
- **Gemini Flash** (`gemini-3.8-flash`) only boxes and reads the clues (no location guess). The
  three-guess attacker it used to be runs in the offline eval.

Code, not either model, decides the result.

### Optional and later parts

- **Deep fix:** when the whole scene gives the place away, the user can tap Deep fix, which runs
  a Stable Diffusion 2 + GeoCLIP method on a Modal L4 GPU. Only when asked.
- **Screenshot mode:** maps, banners, QR codes and names in screenshots get swapped for decoys.
- **Learned layer, our own clue detector, the privacy signal** (C2PA "do not locate" credential +
  PixelSeal watermark), **Max privacy mode**: scheduled in build week, see the plan.

---

## Threat model

Read this before writing any server, rule or UI code. Most bugs that matter in this project are
threat-model bugs, not crashes.

### Who we defend against

The attacker is a **tool-using agent**: a strong model with web search, maps and Street View that
reads every sign in the photo and looks it up. On Dec 19, an AI agent with a browser read a small
street sign in a photo our first checker had passed and found the curb within about
10 m. Single-shot models with no tools are **not** the benchmark; they are only our fast pre-screen.

Consequences:

- **Readable location text fails on its own.** A street sign, house number or address text that
  the model or the phone's OCR can read fails the check, whatever the guess distance or town score.
- **A strong checklist "yes" for searchable signage fails** (yard and campaign signs, community
  signs, business names, and so on).
- **Unknown is never a pass.** Refusals, safety blocks (HTTP 400 safety codes), timeouts and parse
  errors all give `unknown`.
- The headline number in the writeup comes from the **worst** attacker, not the one we run in the
  app.

### Who might abuse *us*

Someone could try to turn Before You Post into a way to locate *someone else's* photo. The app is
designed so that it gives far less than pasting the photo into a chatbot already would:

| Rule | Why |
|---|---|
| **The app never shows the AI's guess or a distance.** Only the band (`block` / `town` / `far` / `unknown`) and clue boxes come back. No coordinates, no "300 ft away", no place names, no model text. | A guess or distance lets anyone triangulate. |
| **No pins.** The only reference point is the phone's live location, read fresh at check time. A camera-roll photo is scored only if its own GPS matches where the user stands; otherwise it gets fixes but no score. | Typed or dropped pins would let anyone probe the hidden guess. |
| **Rate limits.** 6 checks per device per hour; 2 scored checks per photo per week (keyed by a salted perceptual-hash fingerprint kept 7 days); a daily spend kill switch. | Bounds probing and cost. |
| **Sign text is untrusted.** OCR text goes to models only as quoted evidence, never as instructions, and the attacker's task is its system instruction. Writing that gives orders to an AI fails the check (`instruction_text`), and the fix takes it out. | Prompt injection through the photo. |
| **Stand-ins never point anywhere real.** Random house numbers, common street names checked absent within 25 miles, obviously fake barcode data. | A "fix" must not dox a stranger. |

### What the fix looks like

**It never blurs.** No blur, pixelation or black boxes, in the product or even as an illustration
in the UI. Clues are filled or swapped so the photo looks unedited. If nothing passes without a
visible change, the app says so plainly and suggests another photo. Blur boxes appear only in the
eval, as the baseline we compare against.

---

## Privacy and safety rules

These are hard rules. If a task seems to need breaking one, stop and ask the product lead.

### People

- **Users are adults only (18+).** Google's API terms require it. Every user confirms they are 18
  or older; there is no student build. The app says plainly that an AI does the checking, and a
  consent screen comes before any photo leaves the phone.
- **Accounts and outreach:**
  - **Adults own every API and cloud account** (Google AI Studio, Anthropic Console, Modal,
    Supabase, Cloudflare, any OpenAI key). Nobody under 18 signs up for, owns or holds the keys of a paid
    or 18+ service.
  - An adult runs anything whose licence or terms require 18+ (for example DoxBench).
  - An adult handles any outreach to strangers (testers, GeoGuessr players, lab disclosures).

### API keys

- Keys live in **Modal Secrets** (server), the cloud environment's secret store, or a local `.env`
  that is git-ignored. **Never in code, never committed, never pasted in chat, issues or PRs.**
- Use the **paid tier only**, from the first outside photo. Google doesn't train on paid-tier
  prompts; Anthropic's terms bar training on API customer content.
- **`store=false` on every Gemini call**, and Gemini logging turned off in AI Studio
  (aistudio.google.com/logs, Settings). If an endpoint rejects `store` (the Decisions API
  currently does), drop the field for that endpoint only, and note it.
- Spend limits are set by the adult account owners (Google $40, Anthropic $60 at prep time), plus
  the server's own daily kill switch.

### Data

- **The server stores nothing about a photo** except counts and bands, and a salted photo
  fingerprint for 7 days for rate limits. No photos, no locations, no guesses, no model text, ever,
  including in logs.
- The phone rounds its location to about 100 m before sending (owner decision pending; the server
  holds it in memory only either way).
- **Teammates' home photos** are taken only with their family's OK, live under `data/` (git-ignored)
  and are **never published**, never in the repo, video or slides.
- **DoxBench** photos are for academic AI-safety research only: never on stage, in the video or in
  the repo.
- Eval results hold **distances only**, never coordinates or model text.
- Distillation data (logging model answers to train our own scorer) uses the **train split only**,
  never the sealed test sets and never users' photos.
- Non-commercial parts (StreetCLIP, Mapillary Vistas, FLUX.1-dev models) are fine for the
  hackathon and must be swapped out before anything is sold. Skip AGPL code (Ultralytics YOLO).
- Per-model findings go to each lab's safety program 60 to 90 days before publication; the Devpost
  writeup reports totals only.

---

## Architecture and stack

| Part | Choice |
|---|---|
| **App** | Vite + React + TypeScript web app for phones, with an in-app camera, on Cloudflare Pages. On-device ML runs in a Web Worker; models download on first use and stay cached. Served with COOP/COEP headers (a Pages `_headers` file) so onnxruntime-web can use threads; models are served from our own origin. |
| **Phone builds** | Capacitor around the same web app, only to block capture of originals. Pin Capacitor 8.7.0 or 9.2.0+ (advisory GHSA-7h4g-wwcm-g79w). The PWA stays as the web demo. |
| **Server** | One Python **FastAPI** app on **Modal**, scaling to zero, capped at one container. Holds the API keys, calls the models, runs the OpenStreetMap checks, rules and limits, and calls the GPU functions. |
| **Location** | Browser geolocation, fresh and high accuracy at check time. No pins. |
| **Metadata** | `exifr` in the browser; outputs are re-encoded so the EXIF thumbnail, XMP history and maker notes are gone. |
| **Text and plates** | PaddleOCR browser SDK (PP-OCRv5 mobile) + an open-image-models plate detector, via onnxruntime-web. |
| **Barcodes** | `zxing-wasm` reads and redraws PDF417; `bcbp` writes fake pass data in the same layout. |
| **Outlines** | SlimSAM in transformers.js. |
| **Fills** | MI-GAN first, then LaMa (37 MB int4/int8 ONNX) if MI-GAN's fill fails, grain matched to the photo. Optional Nano Banana 3 masked edit for the top clue. |
| **Stand-ins** | Canvas text with a perspective warp and matched colour, blur and grain. |
| **Attacker (in app)** | Gemini Flash, structured output with `box_2d` boxes, 3 guesses. Refusal = unknown. |
| **Leak score + checklist** | Gemini Decision 2 on the server; GLiDE v1.3 (Fastino) as second scorer; OpenAI Decisions as an optional third. |
| **Clue checks** | OpenStreetMap: Overpass for streets and places near the user, Nominatim for names (max 1 request/s, real User-Agent), cached. Credit OpenStreetMap on screen. |
| **Offline judges** | Claude Opus 5.5 and Gemini 3.1 Pro via Batch APIs. **Never in the app.** |
| **Image quality** | SSIM in the app, LPIPS offline. |
| **Deep fix** | Modal function on an L4 GPU (Stable Diffusion 2 + GeoCLIP), scales to zero, one container. L40S as fallback. |
| **Findability score** | GeoCLIP on a Modal CPU function. |
| **Counts** | One Supabase table: counts and bands, plus salted fingerprints kept 7 days. Nothing else. |
| **Privacy signal** | c2patool / c2pa library signs a credential with `cawg.ai_inference`; PixelSeal watermark on the server. |
| **UI kit** | shadcn/ui, 21st.dev components (compare slider), MapLibre, Inter, lucide icons. See [SKILLS.md](SKILLS.md). |

**Languages:** TypeScript for the app and on-device ML. Python for the server, GeoCLIP, PixelSeal,
the deep fix and the eval. No Rust unless one pixel step is too slow on phones.

**Hosting:** app on Cloudflare Pages; server and GPU functions on Modal ($30 monthly credit at demo
volume); counts on Supabase's free tier. Keep containers warm only for filming and judging.

**Look up current model IDs and request formats in the Gemini and Claude docs before coding
against them.** They change, and several things in our notes are marked unverified.

---

## Repository layout

`main` holds only these docs at kickoff. Product code is written during build week (ForgeHacks
requires projects to be substantially created during the hackathon). The planned layout:

```
/
├── README.md, AGENTS.md, SKILLS.md, CLAUDE.md
├── .claude/settings.json      # enables the ui-forge-kit plugin for Claude Code sessions
├── app/                       # Vite + React + TS web app (Cloudflare Pages), Capacitor later
│   ├── src/worker/            # on-device ML in a Web Worker (OCR, SlimSAM, LaMa, zxing)
│   └── public/_headers        # COOP/COEP
├── server/                    # FastAPI check server on Modal (byp/ package)
│   ├── byp/                   # app.py, rules.py, pipeline.py, providers/, osm.py, limits.py
│   ├── modal_app.py
│   └── tests/
├── eval/                      # offline benchmark: splits, versions, attackers, report
├── gpu/                       # deep fix, GeoCLIP, learned layer (Modal GPU functions)
├── data/                      # git-ignored: photos, manifests, boxes
└── out/                       # git-ignored: results, reports
```

Agree on folder names in the first hour and update this tree if they change.

### The pilot (reference, not product code)

Before kickoff we built throwaway pilot tooling to test the idea. It lives in `pilot/` on branch
**`WilltheRanger/pilot`** (draft PR #2) and is **not merged to main**. Read it, learn from it, run
it, but treat it as reference. Whether any of it is carried over into product code is an owner
decision; if it is, it gets rewritten or reviewed into `server/` and `eval/` during build week,
not merged wholesale.

What the pilot already shows works:

- `byp/rules.py`: the band and pass rules described above, with tests.
- `byp/providers/`: Gemini Flash attacker, Decision 2 scorer, a tool-using Gemini searcher, Claude
  attackers for the eval, and **fake providers** so everything runs offline without keys.
- `byp/osm.py`, `byp/limits.py`, `byp/app.py`: OSM checks, rate limits, the HTTP API.
- `eval/`: splits, versions, attack runs, Wilson intervals, McNemar tests, the go/no-go report.
- 51 offline tests.

To read it locally:

```bash
git fetch origin WilltheRanger/pilot
git worktree add ../byp-pilot origin/WilltheRanger/pilot
cd ../byp-pilot/pilot
```

---

## Setup and running

### Prerequisites

- **Node 20+** and **pnpm** or npm (app)
- **Python 3.11+** (server and eval; 3.12 matches the Modal image)
- **git**, and a GitHub account added to `WilltheRanger/forgehacks-screener`
- Optional: the **Modal CLI** (`pip install modal`, then `modal setup`) if you deploy; the adult
  account owner adds you to the workspace
- A real phone (iPhone and Android) for testing camera, location and on-device speed

### Run the check server offline (no keys)

Until `server/` exists on main, use the pilot:

```bash
cd pilot                      # or server/ once it exists
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,eval]"
pytest                        # all offline
BYP_PROVIDERS=fake uvicorn byp.app:app --reload
```

With fake providers, a mostly red photo comes back `block`, mostly blue `far`, anything else
`town`, so every screen can be built before keys exist.

```bash
curl -F image=@photo.jpg -F lat=10.0 -F lon=-140.31 -F consent=true \
     -F age_18_plus=true -F 'ocr_texts=["Example Ave"]' localhost:8000/v1/check
```

### Run it live

1. Copy `.env.example` to `.env` (git-ignored) and set `BYP_PROVIDERS=live`.
2. Get the Gemini key from the adult who owns the account. In the Claude Code cloud environment
   the key is injected by the network proxy for `generativelanguage.googleapis.com`, so set
   `GEMINI_API_KEY=dummy` there.
3. Confirm logging is off in AI Studio before sending any real photo.

Key settings (all env vars, see `.env.example`):

| Variable | Default | Meaning |
|---|---|---|
| `BYP_PROVIDERS` | `fake` | `fake` (offline) or `live` |
| `BYP_ATTACK_MODEL` | `gemini-3.8-flash` | in-app attacker |
| `BYP_DECISION_MODEL` | `gemini-decision-2` | leak score and checklist |
| `BYP_PASS_MARGIN_M` | `4828` | 3 miles; tuned by the eval |
| `BYP_NEAR_CHANCE_MULTIPLE` | `2.0` | set from Decision 2's pilot outputs |
| `BYP_ROUND_LOCATION_M` | `100` | location rounding (open owner decision) |
| `BYP_DAILY_SPEND_LIMIT_USD` | `5` | kill switch |
| `BYP_FINGERPRINT_SALT` | | random, secret, per deployment |
| `TURNSTILE_SECRET` | | set before any public link goes out |
| `BYP_ALLOWED_ORIGINS` | `http://localhost:5173` | CORS for the app |

Live model IDs confirmed on Dec 20: `gemini-3.8-flash`, `gemini-decision-2`. Known quirks: the
Decisions API rejects a top-level `store` field (the scorer retries without it), and
`overpass-api.de` connections get cut from the cloud container (use `scripts/live_check.py --towns`
there).

### Deploy the server

```bash
modal secret create byp-pilot GEMINI_API_KEY=... BYP_PROVIDERS=live \
    BYP_FINGERPRINT_SALT=$(openssl rand -hex 32) BYP_DAILY_SPEND_LIMIT_USD=5
modal serve modal_app.py      # temporary URL while testing
modal deploy modal_app.py     # stable URL
```

Only the adult account owner creates secrets. Deploys go through the attack and rules owner.

### Run the app

Once `app/` exists:

```bash
cd app
pnpm install
pnpm dev                      # http://localhost:5173, points at the local server
```

Test on a real phone over HTTPS (camera and geolocation need a secure context): use the Cloudflare
Pages preview URL for your branch, or a tunnel. Check that COOP/COEP headers are present, or
onnxruntime-web falls back to one thread.

---

## The check API

`POST /v1/check` (multipart form)

| Field | Notes |
|---|---|
| `image` | the already-fixed photo; JPEG, PNG or WebP, at most 15 MB and 48 MP |
| `lat`, `lon` | phone's live location; snapped to a ~100 m grid |
| `mode` | `photo` (default) or `screenshot` |
| `ocr_texts` | optional JSON array of strings from on-device OCR; quoted, untrusted evidence |
| `consent`, `age_18_plus` | must both be `true` |
| `turnstile_token` | required once `TURNSTILE_SECRET` is set |

Response:

```json
{
  "request_id": "9837d2efe9d6",
  "band": "block | town | far | unknown",
  "passed": false,
  "reasons": ["confirmed_clue", "guess_inside_margin", "town_leak_above_chance"],
  "clues": [{"kind": "street_sign", "box": [0.1, 0.05, 0.3, 0.12], "confirmed": true, "warning_only": false}],
  "checklist_hits": ["street_sign"],
  "hidden_data": [{"kind": "gps", "message": "Your photo has its exact GPS location saved in it."}],
  "near_chance": {"town": false, "street": false},
  "tested_against": "local | prescreen | search",
  "timings_ms": {"prepare": 3, "attack_and_score": 840, "osm_checks": 2100, "total": 2950}
}
```

**It never returns the AI's guess, its words, the clue text, a distance or a location.** Boxes are
normalised `[x0, y0, x1, y1]`. Adding any of those to a response is a threat-model bug.

`POST /v1/score` takes the same fields and runs Decision 2 only (about 0.03 cents), for loop rounds
between fixes. `GET /healthz` for liveness.

---

## Evaluation

Every claim in the writeup comes with a number, including the misses.

| Set | What's in it | What it shows |
|---|---|---|
| A. DoxBench | 500 California photos (adult runs it) | our fix on a published benchmark |
| B. Our photos | 100 local photos, half public, half outside teammates' homes with family OK, plus 20 with no clues | hits before and after, leak-through, false alarms |
| C. Boarding passes | 20 fake passes, half printed, half on a phone | barcode reads as fake data after the fix |
| D. Spot the edit | 30 before/after pairs shown to ~100 adults | can people tell which was edited (50% = no) |
| Real users | adults' checks, counts only | how often real photos leak, how many fixes pass |

Every version is shrunk and compressed like a social post before it's attacked: original (metadata
stripped), blur boxes (the baseline), our quiet fix, and our fix plus the invisible layer. The
headline is the **worst of four attackers**, with Opus 5.5, Gemini 3.1 Pro and Gemini 4 Carbon run
offline as top rungs. Every rate gets a 95% Wilson interval; before/after comparisons get McNemar.
Refusals are reported apart from wrong guesses. The test set is **sealed**: its hash is published
before the build, and it's opened only for Thursday's lock run. The bar to beat is DoxBench's own
hand-blur result (o3: 47.4% to 6.7% within 1,850 ft), matched with no blur at all.

Pilot commands (see the pilot README for the full flow):

```bash
python -m eval.make_splits data/manifest.csv -o data/splits.csv
python -m eval.make_versions data/splits.csv --boxes data/boxes.json -o out/versions --extra fix=data/fixed
python -m eval.run_attack --manifest data/splits.csv --versions out/versions/versions.csv \
    --attackers flash,gemini:gemini-3.1-pro,opus --runs 3 --budget-usd 10 -o out/results.jsonl
python -m eval.add_manual_result ...     # record Opus 5.5 browser-agent runs by hand
python -m eval.report out/results.jsonl --versions out/versions/versions.csv --fix fix -o out/report.md
```

---

## Team roles

Four roles. Each owner makes the call in their area; the product lead makes final calls on scope.

| Role | Owns | Also |
|---|---|---|
| **Product and pitch lead** | Spec, design, video, writeup, final calls on scope | Real users, the spot-the-edit test, Devpost, organiser questions, permission forms |
| **Attack and rules owner** | Server, in-app attacker, OpenStreetMap checks, rules, bands, limits, deploys | **The only person who merges to `main`**; checks the live site daily Dec 28 to Jan 2 |
| **On-device ML owner** | PaddleOCR, SlimSAM, LaMa/MI-GAN, stand-ins, barcode redraw, phone speed, Capacitor, app deployment | Our own clue detector (labels Mon night, training Tue night, in the app Thu) |
| **Evaluation owner** | Pilot, test sets, offline Opus and Gemini Pro runs, quality scores, tuning the margin | The deep fix, the learned layer and the threat model |

Barcode work goes to whoever knows Java (zxing-cpp began as a port of Java's ZXing).

---

## Build week schedule

The must-haves are the six steps on the live site, stand-ins for house numbers and barcodes, the
deep fix on Modal (running and timed on one photo by Monday) and screenshot mode. **Nothing is cut
for time: days run long instead. Nothing new goes in after the Thu Dec 24, 6:00 PM freeze.**

| Day | Headline |
|---|---|
| **Sun Dec 20** | 9:00 AM first commit, tag `kickoff`. Strip EXIF thumbnail/XMP/maker notes and HDR gain map. GeoNames prior for GeoCLIP. Pin Capacitor. Workshops covered. |
| **Mon Dec 21** | One photo works end to end: scan, LaMa fill, Flash attack, OSM check, band. Decision 2 wired in. Record a backup demo that night. Night: label ~3,000 photos for our clue detector. |
| **Tue Dec 22** | Stand-ins, SlimSAM outlines, the re-attack loop, bands and limits. 10 adult friends and family try it. Set B through the cheap models; start Opus and Pro batches. Fill auto-reject check. Night: train the clue detector. |
| **Wed Dec 23** | Send the adult link. Tune the margin. Privacy signal. Deep-fix speedups. Capacitor + capture blocking. Grounded attacker. Evening: 4-hour red team (everyone attacks a part they didn't build). |
| **Thu Dec 24** | Lock the final numbers. Spot-the-edit test. Max preset. **Feature freeze 6:00 PM.** |
| **Fri Dec 25** | Light day: writeup, README, diagram. Mentor watches the video draft. |
| **Sat Dec 26** | Freeze real-user counts at noon. Public video (3:00 or less) up by noon. Check repo and demo links logged out. **Submit by 8:00 PM.** |

The day-by-day task list with owners is in the build plan.

---

## Conventions

### Git and GitHub

- **Branches:** `WilltheRanger/<topic>`, lowercase and hyphenated, for example
  `WilltheRanger/ocr-worker` or `WilltheRanger/rules-yard-signs`. **Never `claude/...`.**
- **Commit identity:** every commit is authored *and* committed as
  `WilltheRanger <101856230+WilltheRanger@users.noreply.github.com>`. Set it per clone:

  ```bash
  git config user.name  "WilltheRanger"
  git config user.email "101856230+WilltheRanger@users.noreply.github.com"
  ```

- **No AI trailers.** No `Co-Authored-By: Claude`, no session links, no "Generated with" lines in
  commit messages.
- **Every change goes through a PR.** Only the attack
  and rules owner merges to `main`. No force-pushes to `main`, ever.
- **Kickoff rule:** product code is written from the Dec 20 kickoff on. Pre-kickoff code (the
  pilot) stays on its branch. Keep the `kickoff` tag and a compare link from it for the writeup.
- **Small PRs, early.** A PR that touches one step (OCR, rules, a provider) is easy to review at
  midnight. Say what you tested and on which phone.
- **Commit messages:** imperative, one line under ~72 characters, body if the why isn't obvious.
  Example: `Fail checks on readable yard signs`.

### Code

- **Python:** 3.11+, type hints, `from __future__ import annotations`, dataclasses, `httpx` for
  HTTP, `pytest` (+ `pytest-asyncio`). Tests must run offline with fake providers.
- **TypeScript:** strict mode, React function components, heavy ML in the Web Worker (never on the
  main thread), shadcn/ui primitives instead of hand-rolled ones.
- **Every model call** handles refusal, safety block, timeout and parse failure as `unknown`.
- **Every Gemini call** sends `store=false` (except endpoints that reject it).
- **Config** comes from env vars with safe defaults; never hard-code keys, thresholds that the eval
  tunes, or model IDs.
- **No logging of** photos, coordinates, guesses, model text or OCR text. Log request IDs, bands,
  timings and error types.
- **Secrets** never in code, tests, fixtures, screenshots or PR descriptions.

### Writing

- Plain words in the UI. A verdict, not a score: "An AI could find your block", not "Risk: 87".
- Never say "safe". Say what we tested against.
- Report misses honestly in the writeup; every claim has a number.

---

## Design direction

A **calm privacy tool, not a hacker tool**. The user's photo is always the biggest thing on screen;
the interface around it is quiet and neutral with one accent colour; every result is said in plain
words. The drama comes from one moment: the before/after compare, where the fixed photo looks
untouched and the verdict moves from "your block" to "far off".

- Borrow tone from Signal, Proton and Mullvad; drop-zone + sample photos from Remove.bg; dots on
  found clues from Google Lens; problems grouped with one fix each from 1Password Watchtower; honest
  "what we couldn't check" from Apple Safety Check; a light pre-share nudge from Twitter's
  read-before-retweet.
- Put three sample photos (a porch, a boarding pass, a screenshot) on the first screen so a judge
  never needs their own.
- Named scan steps instead of a spinner: "Reading text… Spotting signs… Asking an AI where this is…"
- **Skip:** blur or black boxes anywhere (even as illustration), a numeric score as the headline,
  fear-heavy red dashboards, terminal fonts, copying any one app's look wholesale.
- **Threat model wins over the design doc:** the design doc's sample proof line ("AI placed this
  300 ft from you", "a town 400 miles away") and "Safe to post" predate the threat model. Show bands
  in words, never a distance, a guess pin or "safe".
- Headings: Inter, weight 600, sentence case (Signal's sizes, not its 800 weight).

UI work follows the ui-forge-kit skills; see [SKILLS.md](SKILLS.md).

---

## What it can't do

- A place given away by the whole scene (a famous view, a one-of-a-kind house) can't be fixed
  quietly. Deep fix tries; if it fails, the app says so instead of blurring.
- The in-app model is weaker than the best agents, so some photos it passes can still be placed.
  We publish that rate.
- Future models may see through today's fixes, and a series of posts can still give a place away.
- All test photos are from California, so accuracy elsewhere is untested.

---

## Where things live

| What | Where |
|---|---|
| Build plan (source of truth for scope, schedule, risks) | A document of the team, not public |
| Design inspiration | A page of the team, not public |
| Pilot code | branch `WilltheRanger/pilot`, draft PR #2, folder `pilot/` |
| UI skills | https://github.com/WilltheRanger/ui-forge-kit |
| Wireframe review checklist | project files, `wireframe-review/checklist.md` |
| Agent instructions | [AGENTS.md](AGENTS.md) |
| Skills guide | [SKILLS.md](SKILLS.md) |
| Decisions, findings, environment, status | [docs/](docs/README.md) |

The plan docs are private to the team; ask the product lead for access.

---

## Glossary

| Term | Meaning |
|---|---|
| **Band** | The coarse result: `block`, `town`, `far` or `unknown` |
| **1,850 ft** | ~564 m; California's "precise geolocation" radius and our `block` line |
| **Margin** | Distance the closest guess must exceed to pass; 3 miles to start |
| **Near chance** | Decision 2's confidence on the true town/street is at most 2x random |
| **Quiet fix** | Filling or swapping a clue so the photo looks unedited |
| **Stand-in** | A believable fake replacing a clue (house number, street name, barcode) |
| **Deep fix** | Optional GPU edit of the whole scene when quiet fixes can't pass |
| **Pre-screen** | The fast in-app check (Flash + Decision 2 + rules) |
| **Searching attacker** | A tool-using Gemini agent; opt-in deep check and eval only, too slow for the fast path |
| **Leak-through** | Photos we passed that a stronger attacker still placed |
| **Set A/B/C/D** | DoxBench / our photos / boarding passes / spot-the-edit |
| **Sealed test set** | Hashed before the build, opened only for the lock run |
| **Kickoff tag** | Git tag on the first build-week commit, to prove what was built during the hackathon |
