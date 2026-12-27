# How a photo gets fixed

Pick a photo at `/#/check` and agree to send it. Our server finds what gives the place away, swaps it for something believable and checks the fixed photo again. It takes about a minute, and the app shows each clue as it is found and swapped.

Every fix runs on the server (owner, Dec 21). The phone used to scan and repair photos by itself, and the lettering it drew looked pasted in. So there is no offline mode: when the server can't be reached, the app says that it couldn't check the photo.

## What happens to a photo

| Step | Where | What happens |
|---|---|---|
| 1. Pick | phone | The app opens the photo (an iPhone's HEIC too, with a decoder that runs on the device where the browser has none) and reads the GPS saved in the file, only to see whether the photo could have been taken here. It also asks the server what it can do today, which wakes a sleeping one. Nothing about the photo leaves yet. |
| 2. Agree | phone | The consent step says what is sent and to whom, and that the app is for ages 18 and over. The privacy level is set there too. |
| 3. Copy | phone | The picture is drawn again: upright, a JPEG, at most 2,048 pixels on the longer side. The location, time, camera and thumbnail in the file stay on the device, and so does the file's name. A copy that came out empty isn't sent: Safari on an iPhone can paint nothing and not say so. |
| 4. Find | server | A fast model boxes the clues in the whole photo and in four close-ups. Gemini Decision 2 picks the ones that give the place away and what each should become. The app gets their types and boxes. |
| 5. Swap | server | Nano Banana edits all of them at once, each on its own crop, and only what changed there is pasted back. The app hears about each one. At Normal, hills, trees, a house or a landmark stay as they are if they are what the photo shows. |
| 6. Check again | server | The full check runs on the fixed photo: can it still be searched for, is anything still readable, does a name in it exist nearby. If it fails, the fix goes round again, at most twice more and not once five minutes are over. Hills, trees and other parts of the scene are only painted again where that can still help. |
| 7. Show | phone | The app goes over the answer once more, checks the JPEG it was given and shows both copies. That JPEG is what gets shared, downloaded or saved. "What left this device", a small line under the answer, opens a receipt: what was sent, what stayed on the device and what our server keeps. |

The receipt also says what the AI services keep. The fields, the progress lines and how stand-ins are made are in [api.md](api.md).

A random number goes with each copy. The app makes a new one whenever it opens, so that a street gets [the same new name](made-up-names.md) in every photo of a visit.

## How it can end

| The app says | When |
|---|---|
| The AI couldn’t place it | The photo passed. The answer has to add up (`web/src/lib/verdict.ts`): one that is incomplete or contradicts itself isn't a pass. It adds that "Far off" means it passed our check, which is no distance and no promise. It names what had to stay in the picture, and says to choose another photo if people would know it. |
| Nothing but the fixed photo, labelled "Not scored" | An AI found nothing left to search for, but the photo wasn't taken where the person is now, or it has had its two scores for the week. The receipt says which. |
| The view can still give the place away | The same, but Normal left the view in (hills, trees, a house or a landmark). Our check missed with it, and another AI may not. The step beside "Download" ("Share" on a phone) is Strong, which changes it. |
| You kept the street sign | The person pressed "Keep original" beside a clue, after any ending with a fixed copy. The app puts that clue back as it was, on the device (`web/src/lib/put-back.ts`): nothing is painted and nothing is sent. Our check looked at the copy with every fix, so this one is labelled "Not checked", never with an answer, and can't be saved to the account. "Use the fix" and "Use all fixes" bring the fixes back. |
| It still gives your town away | Something still gives the place away, and there is a stronger level to try. If only the view does, it says "The view still gives your town away". |
| We can’t hide this one | The same after Max, the last level. The app lists what it had to leave, and says to choose a photo without it. |
| We couldn’t check this one | A part of the check gave no answer, or the server couldn't be reached. Never a pass. |
| Test run complete | The server gives example answers (`BYP_PROVIDERS=fake`), so the photo has no verdict. |

All but the last two leave a copy to share or download, and to save to an account where the server has them. Saved
copies stay in that browser. One that still gave the place away says so when it is opened.

## When a photo gets a score

A score compares the photo with where the phone is at that moment, never with a place somebody types in. So only two kinds of photo can get one: a photo taken with the app's own camera, and a photo whose saved GPS is within 100 m of the phone. The app refuses a reading that is older than 30 seconds or less accurate than 100 m, and rounds the one it sends to about 100 m.

Any other photo is sent without a location. It gets the same fixes and is never compared with a place, so nobody can use the app to test where somebody else's photo was taken.

## Run it on your machine

No keys needed. Start the check server with example answers:

```sh
cd pilot
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
BYP_PROVIDERS=fake BYP_ALLOWED_ORIGINS=http://localhost:5173 \
  python -m uvicorn byp.app:app --port 8000 --no-access-log
```

And the app, with Node 24, in a second terminal:

```sh
cd web
npm ci
VITE_API_BASE_URL=http://localhost:8000 npm run dev
```

Open [the app](http://localhost:5173/#/check) and pick a photo. Without `VITE_API_BASE_URL` the app only plays its samples.

To run both from one address, as the deployed server does, run `VITE_API_BASE_URL=/ npm run build` in `web/` and start the server with `BYP_WEB_DIR=../web/dist`. For a separate API origin, build with its HTTPS address and allow the web origin in `BYP_ALLOWED_ORIGINS`. The camera and the location need HTTPS or localhost.

## Optional services

All additions default off or unconfigured. Keep keys on the adult-owned server. The only one that belongs in the web build is the public key of the [bot check](#bot-check).

| Setting | Effect |
|---|---|
| `BYP_PROVIDERS=live` | Uses actual check providers. The server needs its usual Gemini and OpenStreetMap configuration. |
| `BYP_SERVER_FIX=0` | Turns `/v1/fix` off. The app can then only say that its fixer is switched off. |
| `BYP_FIX_ENGINE=fill` | Finds and fills clues without an image model. See the [pilot README](../pilot/README.md). |
| `BYP_PAID_PROVIDERS=1` | Allows additional paid name probes and the live masked edit when the corresponding provider is configured. |
| `BYP_NANO_EDIT=1` | Enables `/v1/enhance`, a single masked edit of an already fixed copy. The app doesn't use it. |
| `BYP_GEOCLIP_TRAP=1` | Requires the `geoclip` extra. At Modal build time this also selects one L4 and preloads the CLIP backbone. `BYP_CLIP_PATH` may point to an existing snapshot for offline use. |
| `BYP_SEARCH_ATTACK=1` | Enables the separate searching attacker for copies that pass the first attack. |
| `BYP_OVERTURE_INDEX` | Absolute path to a local, read-only Places index. An existing Modal volume can be mounted at `/overture` via `BYP_OVERTURE_VOLUME` at build time. |
| `GOOGLE_PLACES_API_KEY` | Enables [Places Text Search](https://developers.google.com/maps/documentation/places/web-service/text-search). Matches need the same normalized name and a returned point within the check radius. |
| `GEMINI_API_KEY`, `BYP_MAPS_MODEL` | Enable the [Maps-grounded probe](https://ai.google.dev/gemini-api/docs/maps-grounding). Only the quoted business name is sent as evidence. No photo or coordinates accompany the query. Only structured Maps citations count. |

### Bot check

Cloudflare Turnstile. With `TURNSTILE_SECRET` set, the server takes no photo without a fresh proof, and the site can only get one with the public key that belongs to that secret. So the site goes first:

1. The adult who owns the Cloudflare account opens Turnstile in its dashboard and adds a widget: mode Managed, for the hostname `before-you-post.pages.dev`, and the server's own address if people use the copy of the site there. It comes with a site key, which is public, and a secret key.
2. On GitHub, add the site key as `VITE_TURNSTILE_SITE_KEY` under Settings > Secrets and variables > Actions > Variables. Then run "Deploy the site" by hand, because a new variable doesn't start it. Visitors notice nothing yet.
3. The Modal owner builds the server's copy of the site with the same key ([how](../pilot/modal_app.py)), adds the secret key to `byp-pilot` as `TURNSTILE_SECRET`, deploys the server and [restarts it](team-guide.md#deploy-the-server).
4. `turnstile` in `/healthz` is now `true`. Fix a photo on the site to see that it works.

To turn it off, remove `TURNSTILE_SECRET` and restart the server. The key in the site does no harm.

| Server | Site | A photo |
|---|---|---|
| no secret | with or without a key | needs no proof |
| the secret | its key | needs one. Most people see nothing, some get a box to tick |
| the secret | no key, or a page opened before it had one | isn't sent: the app says that the bot check isn't set up |
| the secret | another widget's key | is refused: "We couldn't verify this browser" |
| a wrong secret | any key | is refused: "Something went wrong on our side". The server's log says `the bot check gave no answer: invalid-input-secret` |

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

From `web/` run `npm test` and `npm run build`, which type checks first. From `pilot/` run `python -m pytest -q tests`. With the optional dependencies and weights available, run `BYP_TEST_GEOCLIP=1 python -m pytest -q tests/test_trap.py`, which uses a synthetic image.

Then walk through the app by hand against the fake server: a photo with GPS in it, one without, one with the location refused, the server stopped halfway, and the way back to another photo. Look at the request in the browser's network panel: the image it carries has no EXIF, and a photo that wasn't taken here goes without `lat` and `lon`. Real phones, live paid providers and deployment need separate validation.
