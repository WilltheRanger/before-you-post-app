# Photo fixer

Pick a photo at `/#/check`, confirm you’re 18 or older and choose **Fix quietly**. Every build starts on the device. You can compare the original with the edited copy, zoom, mark missed details with **Touch up an area**, undo the last touch-up and save the copy. Sharing uses the edited JPEG only.

## Run locally

Use Node 24. The first build downloads public OCR and fill weights and verifies their SHA-256 digests. Model files and WebAssembly are served from the app’s origin. A browser never needs to ask a model host for a file while processing a photo. The town detector downloads 23.3 MiB the first time it runs. When storage is available, the worker caches one version of the public weights in IndexedDB and checks the build’s SHA-256 digest before reuse. It never writes photos or readings to this cache.

```sh
cd web
npm ci
npm run dev
```

Open [the local fixer](http://localhost:5173/#/check). With `VITE_API_BASE_URL` unset there is no photo upload, location request or online verdict. The sample picker uses the team's illustrations and scripted screens. Use the file picker to exercise real inference.

To test the whole interface without calling paid services, build for the same origin and serve the app from the API. Run from the repository root in a fresh shell.

```sh
cd web
npm ci
VITE_API_BASE_URL=/ npm run build
cd ../pilot
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
BYP_WEB_DIR="$PWD/../web/dist" BYP_PROVIDERS=fake BYP_NANO_EDIT=1 \
  python -m uvicorn byp.app:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open [the combined app](http://127.0.0.1:8000/#/check). Fake providers use the real browser pipeline, the server’s analytic prefill and scripted checks. They never give the app a live pass. The optional GeoCLIP model is separate. Camera and location need a secure origin. For a separate API origin, build with its HTTPS address in `VITE_API_BASE_URL` and allow the web origin in `BYP_ALLOWED_ORIGINS`. Keep the isolation headers on the page, workers and their 304 responses.

## The seven stages

| Stage | What happens |
|---|---|
| 1. Read | A worker decodes the upright photo at up to 2,048 pixels on the long edge. It keeps file GPS separate, detects text with PP-OCRv5 mobile, and checks for codes with ZXing and visual patterns. All exports start from pixels. |
| 2. Find local details | A [detector trained on SAM 3 masks and street photos](../training/README.md) checks bins, mailboxes, meters, signs and signals. It compares each outline against the surrounding scene in one pass on the phone. |
| 3. Repair | Reconstruct the sign surface, fill remaining holes from neighbours and use MI-GAN on up to two textured patches per pass. Restore a little local grain. Replace eligible text or machine-readable codes with stand-ins. Recolour the selected silhouettes or erase small ones in Max. |
| 4. Check the JPEG | Draw the optional faint “location withheld” notice. Encode, decode and compare the scene outside the edits using local structure, colour drift and overall coverage. Read the full JPEG and four overlapping zooms. Retry remaining clues once. A failed scene check stops the edit. |
| 5. Optional online check | With consent, remove any remaining readable location stand-ins, verify eligibility and send the edited JPEG, surviving text and rounded live location to `/v1/check`. Check names and apply the server’s rules. |
| 6. Refine | Use actionable returned boxes for one stronger local pass. With separate permission, request a masked Nano Banana edit, GeoCLIP adjustment or both. Check the returned JPEG’s structure, dimensions, scene and zoomed text. |
| 7. Verify | If the bytes changed, submit the actual export for a second check. Otherwise use the result for the same bytes. Never re-encode after that check. A failed edit or missing reply restores the local copy with any earlier warnings and no pass. |

**Normal** starts with a full-frame text scan. **Strong** adds tiles on the first read. **Max** can also fill a small, isolated street object when its outline is clear and the background is plain. Traffic lights keep their shape and lit colours. The worker can leave an uncertain detail for review without touching the pixels. All levels re-read the finished JPEG at higher zoom.

Stand-ins, local detail edits and the notice have individual switches. The phone uses generic words, changed digits or visibly dummy code data. It leaves street text blank because it cannot verify an invented name offline. A locally recognised replacement must match both its text and its location.

Words that read the same in any English-speaking town (STOP, OPEN, HAPPY BIRTHDAY) and the number on a speed limit sign stay as they are: they don’t narrow a place down, and changing them would make the photo look edited. The list is in `web/src/worker/common.ts`. Names, trades, kinds of place, listings and other languages are not on it.

When a street sign crosses another panel with the same paint, the worker can straighten that second panel for one extra text scan. A name and a street suffix must both be present for an automatic repair. The fill follows changes in the light across the panel and leaves its metal rim intact. The worker checks the same angle again on the JPEG. A partial reading on a confirmed sign still needs review.

If a zoomed view mistakes a signal lens or round meter fitting for a digit, the worker keeps the reading for review and avoids filling in the hardware. A possible number still blocks a pass. If the only new reading looks like a fragment of the optional notice, the worker can use its one retry to move the notice away from the original pixels. It checks the new JPEG again in full and at higher zoom. A number, an address or a previous reading under either position rules out that move.

In a [held-out Open Images check](../training/README.md#what-was-measured) the detector found 87 of 98 eligible targets before editing. Recolouring covered 70 of them in the isolated paint test. A separate check against explicit human labels found more false alerts for signs and parking meters. Zoom in on small or partially hidden signs, bins and street furniture. Use **Touch up an area** to remove misses.

A last-resort crop is a preview. When there are boxes, the crop must avoid them, keep the centre and retain at least 55% of the image. With a failed check but no boxes, the app can suggest a mild centre crop. Applying a crop starts a new local scan and drops any earlier online verdict. A manual repair does the same. Undo restores the previous JPEG byte for byte. Inspect the result before sharing. The detector can miss distant clues or change an unrelated detail.

## What leaves the phone

The local path stops after stage 4 unless the user requests the online check. A library photo needs file GPS within 100 m of a live reading. For a direct camera frame the app uses the live reading alone. It rejects readings older than 30 seconds or less accurate than 100 m. It sends a point rounded to about 100 m. No pin or manual location is accepted. The optional edit endpoint needs neither coordinates nor OCR text.

On connected builds, **Online fix options** opens the separate original-upload consent screen. The original file may still contain GPS. `/v1/fix` receives the file and can ask Nano Banana to edit the scene. Only the planned regions are pasted back. `BYP_SERVER_FIX=0` disables this route. A second, local edit after an original upload does not revoke that earlier upload. See [API details](api.md).

The app receives bands, fixed reason codes, clue types and boxes. Provider prose, place names, guesses, distances and OCR values stay out of responses and logs. Checks and edits count toward the same six requests per client per hour. The phone requests up to two scored results per photo per week. An original upload with comparison uses both. Spend and call limits still apply. No photos or GPS are used for training.

## Optional services

All additions default off or unconfigured. The existing live `/v1/fix` image provider is controlled by `BYP_SERVER_FIX` and `BYP_FIX_ENGINE`. Keep keys on the adult-owned server. Never put keys into the web build. The public Turnstile site key is `VITE_TURNSTILE_SITE_KEY`. With `TURNSTILE_SECRET` set, each POST needs a fresh proof.

| Setting | Effect |
|---|---|
| `BYP_PROVIDERS=live` | Uses actual check providers. The server needs its usual Gemini and OpenStreetMap configuration. |
| `BYP_PAID_PROVIDERS=1` | Allows additional paid name probes and the live masked edit when the corresponding provider is configured. |
| `BYP_NANO_EDIT=1` | Enables the optional masked edit. In live mode, [Nano Banana](https://ai.google.dev/gemini-api/docs/image-generation) receives a square of the edited copy with the clue already filled. `BYP_EDIT_MODEL` selects the model. Only the accepted inner repair is pasted back. |
| `BYP_GEOCLIP_TRAP=1` | Requires the `geoclip` extra. At Modal build time this also selects one L4 and preloads the CLIP backbone. `BYP_CLIP_PATH` may point to an existing snapshot for offline use. |
| `BYP_SEARCH_ATTACK=1` | Enables the separate searching attacker for copies that pass the first attack. |
| `BYP_OVERTURE_INDEX` | Absolute path to a local, read-only Places index. An existing Modal volume can be mounted at `/overture` via `BYP_OVERTURE_VOLUME` at build time. |
| `GOOGLE_PLACES_API_KEY` | Enables [Places Text Search](https://developers.google.com/maps/documentation/places/web-service/text-search). Matches need the same normalized name and a returned point within the check radius. |
| `GEMINI_API_KEY`, `BYP_MAPS_MODEL` | Enable the [Maps-grounded probe](https://ai.google.dev/gemini-api/docs/maps-grounding). Only the quoted business name is sent as evidence. No photo or coordinates accompany the query. Only structured Maps citations count. |

### Business names

Build an index once from a complete [Overture Places](https://docs.overturemaps.org/guides/places/) GeoJSON sequence. Use the provider’s published extract bounds in west, south, east, north order. Keep extracts and generated indexes under ignored `data/`. With the server environment active, run from the repository root.

```sh
python pilot/scripts/index_overture.py data/places.geojsonseq \
  --bounds "$WEST" "$SOUTH" "$EAST" "$NORTH" --output data/places.sqlite
export BYP_OVERTURE_INDEX="$PWD/data/places.sqlite"
```

Use a new filename on refresh. The reader treats an existing index as immutable. Without coverage of the entire search circle, a missing name is inconclusive. The server checks up to three distinct names per request across the first attack, editor rounds and any deeper search. It also keeps the existing OpenStreetMap checks. A confirmed nearby name blocks the photo. A name independently findable on Maps keeps the photo from passing. Missing providers, incomplete coverage and an exhausted probe budget cannot establish a miss. An address remains a hard failure even when a model labels it as a shop.

Budget reservations for a pair of additional name probes, a masked edit and a trap operation default to $0.10, $0.20 and $0.04 respectively. Actual charges can vary. Configure the estimates with `BYP_BUSINESS_COST_USD`, `BYP_EDIT_COST_USD` and `BYP_TRAP_COST_USD`. Keep the daily limits in place.

### GeoCLIP

The [GeoCLIP](https://github.com/VicenteVivan/geo-clip) adjustment uses a frozen model. Before JPEG encoding it changes luminance by at most 7 levels out of 255, with a tighter bound on smooth areas and a fade at the edges. It accepts a candidate only when the top probability drops by at least 10% and entropy does not decrease on **both** the export and its social re-encode. That does not prevent location guesses.

The final check compares the top three guesses on each of four versions against the live position. It uses the actual JPEG, the usual social copy (1,080 px at quality 75) and two independent resizes (720 px at quality 65 and 1,440 px at quality 85). The resizes cap the longer edge and never enlarge. A nearby guess on any version vetoes the copy. No improvement, a failed model or an incomplete check leaves the copy unverified.

Run `python scripts/bench_trap.py` from `pilot/` with the installed GeoCLIP extra and cached weights. On Dec 21 the local run on 18 fictional app illustrations met the confidence and entropy criteria for 18/18 on the first pair and 17/18 on the independent pair. Median remaining peak probability across the worse of the first two views was 39.75% of baseline. Mean absolute pixel change was 1.225 levels out of 255. These illustrations have no true location, so this experiment cannot measure the rate of successful geolocation.

## Verification

From `web/` run `npm test`, `npm run typecheck` and `npm run build`. With the dev server running, open `/tests/phone.html?mode=town` and repeat for the other modes below. Each should say PASS. Confirm that no POST happens during a local run.

| Modes | What to check |
|---|---|
| `town`, `off`, `amber`, `mono`, `night`, `sky` | Lit and unlit lenses, colour changes, review in low light and a blank sky |
| `bin`, `meter`, `parcel`, `mailbox` | Recolouring, round fittings and two controls for unintended edits. The current detector misses the illustrated mailbox. That case specifically checks for a wrong edit and reports the miss. |
| `paint`, `crossing`, `panel`, `junction` | Residual lettering, an angled second sign, a blank lower panel and a sign next to a signal |
| `qr`, `texture`, `large`, `ticket` | Dummy barcodes, neural fill, 12 MP input and stamp removal |

Append `&max` to run the same examples with zoom on the first read and small-object removal enabled. Use a synthetic photo when checking consent, compare, crop, keyboard touch-up, undo and save.

For a repeatable check, run `npm run dev -- --host 127.0.0.1` in `web/`. In a second terminal in `web/`, use the optional Playwright CLI (tested with `@playwright/cli` 0.1.27, Apache-2.0) with an installed browser. Use the loopback port Vite reports.

```sh
playwright-cli -s=phone open http://127.0.0.1:5173/ --browser=chrome --mobile
playwright-cli -s=phone run-code --filename=tests/phone-run.mjs
playwright-cli -s=phone close
```

Repeat with `--browser=webkit`. Each fresh session runs 18 cases twice. The runner checks for failed fixtures, page errors, non-GET requests and requests to other origins. It reports the number of town model downloads and lists any missed mailbox separately. A missed object and an unintended edit are different outcomes. These runs emulate mobile browsers and cannot measure phone memory pressure or actual device latency.

From `pilot/` run `python -m pytest -q tests`. With the optional dependencies and weights available, run `BYP_TEST_GEOCLIP=1 python -m pytest -q tests/test_trap.py`. The model test uses a synthetic image. See the [training notes](../training/README.md) for the independent mask evaluation. Real phone performance, live paid providers and deployment need separate validation.
