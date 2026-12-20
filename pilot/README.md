# Before You Post: pilot check server and eval pipeline

Prep-week pilot tooling, built Dec 19 to start testing. It stays on its
branch and is **not merged to main before the Dec 20 kickoff**, since
ForgeHacks projects must be built during the hackathon.

## Threat model

The attacker we defend against is a **tool-using agent**: a strong model with
web search, maps and Street View that reads every sign in the photo and looks
it up. On Dec 19, an AI agent with a browser read a small "Example Street"
sign in a photo our first checker had passed and found the curb within about
10 m. Single-shot models with no tools are not the
benchmark.

So a check runs in two stages:

1. **Pre-screen (fast, ~2 cents):** Gemini Flash single-shot attack plus
   Decision 2's leak score and checklist, then strict rules. Any readable
   street sign, house number or address text fails on its own, and so does any
   name that checks out on the map nearby, or a strong checklist "yes" for
   searchable signage (yard and campaign signs too). Text the phone's OCR read
   counts as well.
2. **Deep check (opt-in, off by default):** a searching attacker, Gemini with Google
   Search grounding, Google Maps lookups and OpenStreetMap tools, on a
   2,048 px copy, bounded by steps, time and cost. If it can't finish, the
   result is unknown, never a pass. It runs only when the server sets
   `BYP_SEARCH_ATTACK=1` and the request sends `deep=true`, and only on photos
   the pre-screen passed. It's off by default because it takes 30 to 170 s and
   didn't beat the pre-screen rules in live tests (numbers below).

The response says which stage a pass survived (`tested_against`: `prescreen`
or `search`), and the app never calls a photo "safe". The headline number in
the writeup comes from the strongest agent (a model with tools), which the
team runs and records with `eval/add_manual_result.py`.

Two parts:

- `byp/`: the server side of one check, as the plan describes it: Gemini
  Decision 2 leak score and clue checklist, the Gemini Flash re-attack,
  OpenStreetMap checks of named clues, and the code rules that set the band.
- `eval/`: the offline benchmark: splits, photo versions, attackers
  (Flash, Gemini Pro, Opus 5.5, Sonnet 5.5, and GeoCLIP run locally), Wilson intervals, McNemar
  tests and the pilot go/no-go.

The on-device parts (PaddleOCR, SlimSAM, LaMa, stand-ins, barcode redraw),
the deep fix, the learned layer and the privacy signal are not here.

## Quick start (no keys)

```bash
cd pilot
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,eval]"
pytest                                    # all offline
BYP_PROVIDERS=fake uvicorn byp.app:app --reload
```

With fake providers a mostly red photo comes back "block", mostly blue
"far", anything else "town", so every screen can be built before keys exist.

```bash
curl -F image=@photo.jpg -F lat=10.0 -F lon=-140.31 -F consent=true \
     -F age_18_plus=true -F 'ocr_texts=["Example Ave"]' localhost:8000/v1/check
```

Live: copy `.env.example` to `.env`, set `BYP_PROVIDERS=live` and
`GEMINI_API_KEY` (paid tier; also turn logging off at aistudio.google.com/logs, Settings), then run the
same command. Deploy with `modal deploy modal_app.py` (see its docstring).

## API

`POST /v1/check` (multipart form)

| Field | Notes |
|---|---|
| `image` | the already-fixed photo; JPEG, PNG or WebP, at most 15 MB and 48 MP |
| `lat`, `lon` | phone's live location; the server snaps it to a ~100 m grid |
| `mode` | `photo` (default) or `screenshot` |
| `ocr_texts` | optional JSON array of strings from on-device OCR; sent to models only as quoted, untrusted evidence |
| `consent`, `age_18_plus` | must both be `true` |
| `turnstile_token` | required once `TURNSTILE_SECRET` is set |
| `deep` | optional, default `false`; `true` asks for the deep check (400 unless the server sets `BYP_SEARCH_ATTACK=1`) |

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
  "tested_against": "prescreen | search",
  "timings_ms": {"prepare": 3, "attack_and_score": 840, "osm_checks": 2100, "total": 2950}
}
```

It never returns the AI's guess, its words, the clue text or the location.
`hidden_data` lists what is saved inside the uploaded file (`gps`, `device`,
`time`, `owner`, `xmp`, `comment`) as fixed sentences, never the values. GPS
in the file fails the check on its own (`gps_in_file`, band `block`); the
other kinds are only reported. The server works on a copy rebuilt from raw
pixels.
Boxes are normalised `[x0, y0, x1, y1]`.

`POST /v1/score` takes the same fields and runs Decision 2 only (about
0.03 cents), for loop rounds between fixes: `{"status", "near_chance", "checklist_hits"}`.

`GET /healthz`.

### How a check is decided (`byp/rules.py`)

- Band comes from the attacker's **closest** of 3 guesses: within 1,850 ft
  is `block`, within 3 miles `town`, else `far`.
- **Readable street signs, house numbers and address text fail on their own**,
  whatever the guess or town score (`readable_location_text`). Confirmed nearby
  on the map, or unchecked because the map was down, they mean `block`.
- GPS still saved in the uploaded file fails and means `block` (`gps_in_file`),
  whatever the photo shows.
- Any other name that checks out on the map near the user means `block`.
- A strong checklist "yes" (>= 0.8, `BYP_CHECKLIST_BLOCK_CUTOFF`) for searchable
  signage fails the check (`checklist_<item>`) and means at least `town`.
- A refusal, safety block or error from the attacker gives `unknown`, never a pass.
  The same goes for Decision 2 (HTTP 400 safety codes).
- Pass needs all of the above to be clean, plus: attacker OK, closest guess beyond the
  margin (3 miles to start), and Decision 2's confidence on the true town
  (and street) at most 2x chance. Town and street choices are each asked
  twice with shuffled option order and averaged.

### Limits (`byp/limits.py`)

Per device: 6 checks an hour. Per photo: 2 scored checks a week, keyed by a
salted HMAC of a perceptual hash. Global: a daily spend kill switch (default
$5). All in memory, one Modal container. They move to Supabase before a
public link goes out.

## Eval workflow

```bash
# 1. manifest.csv: photo_id,path,lat,lon,source,photographer,place_type,condition
python -m eval.make_splits data/manifest.csv -o data/splits.csv      # prints the sealed test hash
# 2. clue boxes (data/boxes.json) and hand-made pilot fixes in data/fixed/
python -m eval.make_versions data/splits.csv --boxes data/boxes.json \
    -o out/versions --extra fix=data/fixed
# 3. attack (resumable; re-run to retry errors)
python -m eval.run_attack --manifest data/splits.csv --versions out/versions/versions.csv \
    --attackers flash,gemini:gemini-3.1-pro,opus --runs 3 --budget-usd 10 -o out/results.jsonl [--leak]
#    attackers: flash (single-shot pre-screen), search (tool-using Gemini), opus, sonnet, gemini:<model>,
#    geoclip (free, local; first: pip install -e ".[geoclip]", then use --runs 1)
# 3b. record runs of the strongest agent (a model with a browser), done by hand
python -m eval.add_manual_result -o out/results.jsonl --manifest data/splits.csv \
    --photo p07 --version fix --attacker opus-agent --lat 10.01 --lon -140.30
# 4. tables, McNemar, go/no-go
python -m eval.report out/results.jsonl --versions out/versions/versions.csv --fix fix -o out/report.md
```

`data/` and `out/` are git-ignored: they come from teammates' home photos.
Results hold distances only, never coordinates or model text.

Claude attackers run without server-side refusal fallbacks on purpose, so a
refusal is recorded as `refused` for the model under test, not re-run on
another model.

## Prior art

Papers we checked so we don't repeat them:

- **GeoCloak** ([arXiv 2610.20055](https://arxiv.org/abs/2610.20055)) is the
  closest. An agent finds location clues, edits them, then adds adversarial
  noise. It reports city-level accuracy falling from 41.2% to 9.9%.
- **GeoShield** ([arXiv 2508.03209](https://arxiv.org/abs/2508.03209),
  [code](https://github.com/thinwayliu/Geoshield), MIT) hides location with
  adversarial noise only.
- **DoxBench** ([arXiv 2504.19373](https://arxiv.org/abs/2504.19373)) is a
  500-photo benchmark of how well AI models locate people. It's set A in our eval.

Code and tools. Only GeoCLIP is wired in; the rest are candidates:

| Tool | Licence | Use |
|---|---|---|
| [GeoCLIP](https://github.com/VicenteVivan/geo-clip) | MIT | local attacker in the eval (`geoclip`) |
| [EasyOCR](https://github.com/JaidedAI/EasyOCR) | Apache-2.0 | reading sign text |
| [Grounding DINO](https://github.com/IDEA-Research/GroundingDINO) | Apache-2.0 | finding clues from a text prompt |
| [LaMa](https://github.com/advimman/lama), via [IOPaint](https://github.com/Sanster/IOPaint) | Apache-2.0 | filling clues in |
| [EgoBlur](https://github.com/facebookresearch/EgoBlur) | Apache-2.0 | its face and plate detectors only, since we never blur |
| [traceless](https://github.com/Anandb71/traceless) | none stated | similar idea; no code copied |

## Single-shot attacker benchmark (Dec 20, 3 photos x 2 runs)

`BYP_ATTACK_MODEL` picks the pre-screen attacker. Distance is the closest of
3 guesses. IMG_1771's true spot is that agent's answer (about 10 m); the coastal
and night spots are approximate, to a few hundred metres.

(A table with every AI model's distances stood here. The labs hear first.)

No single-shot model read the "Example Street" sign, which is why a
readable sign is now a hard block on its own. The newest models think much longer
(thinking tokens drive their cost) without doing better on the street photo.
Costs use third-party prices in `MODEL_PRICES_PER_M`; check Google's page.
Rerun with `scripts/bench_attackers.py truth.json --models a,b --reps 2`.

## Searching attacker: live numbers (Dec 20, one residential photo)

| Setting | Steps | Tools used | Time | Cost |
|---|---|---|---|---|
| model default thinking | timed out after 2 steps | Maps | >110 s (~60 s a step) | ~0.4 c before timeout |
| `low` thinking, 1,080 px | 1 | none | 30 s | 0.2 c |
| `medium` thinking, 2,048 px | 4 | Maps x3 | 156 s | 4.6 c |
| `medium`, 2,048 px, rerun | timed out after 4 steps | Maps | 170 s | 4.1 c |
| `medium`, Maps sub-calls `low`, 6 steps | hit step limit, no answer | Maps x6 | 170 s | 7.5 c |

None of these runs read the "Example Street" sign, and the best guess
was 3.3 km off. An AI agent with a browser found the exact curb. So the searcher
is too slow and too weak for the interactive path; use it as an opt-in deep
check or in the eval, and rely on the hard text rules for the fast path.

Search grounding and Maps grounding can't share one request (HTTP 400), so
Maps is offered as a `maps_lookup` function backed by a separate Maps-grounded
call. Built-in Search plus functions needs `toolConfig.includeServerSideToolInvocations`.
From this container, Overpass connections get cut and Nominatim isn't on the
allowlist, so the OSM tools were off in these runs (`BYP_SEARCH_OSM_TOOLS=0`).
Street View isn't wired in yet: it needs a Maps Platform key.

## Unverified, check on first live run

- **Decisions API request shape.** Built from public write-ups:
  `POST /v1beta/decisions` with `model`, `input` blocks and a `questions` map;
  yes/no questions use type `noul`. The parser is tolerant, but confirm against
  Google's reference.
- **`store: false`** is sent on every Gemini call. The generateContent reference
  documents it as overriding project logging. For Decisions it's unconfirmed, so if
  the API rejects the field, the scorer retries once without it and stops sending it.
- **Model IDs** `gemini-3.8-flash`, `gemini-decision-2` and the Gemini Pro name are
  pinned in env vars. Check them against the models list.
- **Cost estimates** in the spend guard are per-call constants from the plan,
  not computed from usage.
- **OSM:** the true town is the admin_level 8 boundary containing the point,
  falling back to the nearest place node. The true street is the nearest named
  way. Both are approximations to check on local photos.
- **Thresholds** (2x chance, 0.5 checklist cutoff, 3-mile margin) are
  placeholders until the pilot sets them from Decision 2's own outputs.
