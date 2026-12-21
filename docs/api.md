# API for the app

How `web/` (later `app/`) talks to the check server. The server lives in `pilot/` for now; the
routes and shapes are meant to carry over to `server/`.

## Run it with no keys

```bash
cd pilot
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
BYP_PROVIDERS=fake BYP_ALLOWED_ORIGINS=http://localhost:5173 \
    uvicorn byp.app:app --reload
```

Nothing leaves your machine in fake mode. The photo's main colour picks the result:

| Photo | Before | After `/v1/fix` | Screen to build |
|---|---|---|---|
| mostly red | `block` | `far`, passed, 2 fixes | result |
| anything else | `town` | `town`, not passed | miss |
| mostly blue | `far` | `far`, passed, no fixes | nothing to fix |

Limits apply in fake mode too: 6 requests an hour, 2 results per photo a week. Restart the server
to reset them.

## `POST /v1/fix`: one photo end to end

The owner's design (Dec 20): the server fixes the photo. It attacks the photo as sent, then
**Gemini Decision 2 decides** which parts give the place away (the attacker's clue boxes, our own
finders' boxes and a 3 x 3 grid) and what each should become: blanked, swapped for a look-alike
from a far-away kind of place, or removed. **The image model (Nano Banana, `BYP_EDIT_MODEL`) edits
only those parts**, and we paste back just those boxes so nothing else in the photo changes. Then
the attacker tries again. It stops when the photo passes as far off, and goes round at most twice
more (`BYP_FIX_EXTRA_ROUNDS`). A refusal, safety block or error stops it and never passes.

On by default (`BYP_SERVER_FIX=0` turns it off). `BYP_FIX_ENGINE=fill` switches to the earlier
find-and-fill flow (`fix/flow.py`), which needs no image model. A live run takes about one to two
minutes and costs roughly 5 to 25 cents.

To run it live from a cloud container, where OpenStreetMap is blocked, use
`scripts/dev_server.py` with a fixed town list (see its docstring).

Multipart form:

| Field | Notes |
|---|---|
| `image` | the original photo; JPEG, PNG or WebP (HEIC if the server has the `heic` extra), at most 15 MB and 48 MP |
| `lat`, `lon` | the phone's live location |
| `consent`, `age_18_plus` | both `true` |
| `consent_original` | `true`; the user agreed to send the **unfixed** photo. Ask for it separately |
| `compare` | `true` also checks the original, for the "before" result. Uses both weekly checks |
| `mode` | `photo` (default) or `screenshot` |
| `level` | `normal` (default), `strong` or `max`: how hard the fix works. Strong also changes scene clues the planner is less sure of; Max looks finer, allows bigger edits, takes a round more and, where the server runs the searching attacker, must beat it too |
| `turnstile_token` | needed once the server has `TURNSTILE_SECRET` |

```js
const form = new FormData()
form.set('image', file)
form.set('lat', String(coords.latitude))
form.set('lon', String(coords.longitude))
for (const k of ['consent', 'consent_original', 'age_18_plus', 'compare']) form.set(k, 'true')
const res = await fetch(`${API}/v1/fix`, { method: 'POST', body: form })
const result = await res.json() // on an error: { detail }
```

```json
{
  "request_id": "9837d2efe9d6",
  "photo": "data:image/jpeg;base64,...",
  "hidden_data": [{"kind": "gps", "message": "Your photo has its exact GPS location saved in it."}],
  "fixes": [{"kind": "street_sign", "box": [0.15, 0.18, 0.39, 0.24], "action": "filled"}],
  "not_fixed": [{"kind": "skyline", "box": [0.0, 0.1, 1.0, 0.3], "reason": "part_of_the_scene"}],
  "before": {"band": "block"},
  "after": {"band": "far", "passed": true, "...": "the same fields as /v1/check"},
  "timings_ms": {"find": 1700, "fill": 2600, "total": 15000}
}
```

- `photo` goes straight into an `<img src>`. It has the original's size and no metadata.
- `box` is `[x0, y0, x1, y1]` from 0 to 1. For `samples.ts` rects, multiply by 100:
  `x = x0`, `y = y0`, `w = x1 - x0`, `h = y1 - y0`.
- `hidden_data` describes the photo that was sent. All of it is gone from `photo`.
- `action` is `filled` (blanked or removed) or `swapped` (a look-alike). `reason` is `too_big`,
  `still_found` (the last attack still pointed there) or, with the fill engine,
  `part_of_the_scene`.
- `before` is `null` unless `compare` was `true`.

## `POST /v1/check`: check an already-fixed photo

Fields and response are in the [root README](../README.md#the-check-api).

## Showing the result

| `band` | `passed` | Say |
|---|---|---|
| `block` | false | An AI could find your block |
| `town` | false | An AI could find your town |
| `far` | true | The AI was far off |
| `far` | false | Not a pass: the AI missed, but clues are still there |
| `unknown` | false | We couldn't check this photo |

Go by `passed`, not by `band` alone. Never say "safe", and never show a distance or a guess: the
server doesn't send either.

## Errors

| Status | Meaning |
|---|---|
| 400 | bad file, missing consent, bad location |
| 403 | under 18, or the bot check failed |
| 404 | `/v1/fix` isn't switched on |
| 429 | hourly or weekly limit reached |
| 503 | today's checks are used up; show `detail`, which is written for users |

## Running the app against the server

`web/` calls the server when it is built with `VITE_API_BASE_URL`: the server's address, or `/`
when the server also serves the app (set `BYP_WEB_DIR` to `web/dist`; `pilot/modal_app.py` does).
Unset, the app plays its samples only. A picked photo goes through the consent step, the phone's
live location is read once, and `/v1/fix` is called with `compare=true`.

```bash
cd web && npm ci && VITE_API_BASE_URL=/ npm run build
cd ../pilot && BYP_PROVIDERS=fake BYP_WEB_DIR=../web/dist uvicorn byp.app:app   # open localhost:8000
```

### How stand-ins are made (edit engine)

Street signs and house numbers get made-up stand-ins in the same edit that fixes the rest: the
image model re-letters the original sign, so the plate, light and typeface stay the photo's own.
A small vision call then reads each lettered box back; anything that isn't exactly our text is
made plain instead. Because the rules fail any readable sign, ours included, the check runs on a
twin of the photo in which those signs are plain. The photo handed back differs from the checked
twin only by made-up text that points nowhere: random house numbers, and street names the map
says don't exist within 25 miles (if the map can't say, the sign stays plain).
