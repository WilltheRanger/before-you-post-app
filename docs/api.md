# API for the app

How `web/` talks to the check server in `pilot/`.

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
| any of them, sent with no location | `null` | `unknown`; the first and last with only `no_location` | fixed, not scored |

Limits apply in fake mode too. Each client gets 6 requests an hour and each photo gets 2 scored results per week.
Send the same photo again to see the screen for a photo that has had both (`no_checks_left`).

## `GET /healthz`

Returns `ok`, `version` (the commit that was deployed, like `1a2b3c4`, with a `+` if files were changed since; `null` on your
own machine), `providers` (`fake` or `live`) and boolean flags `server_fix`, `anywhere` (`/v1/fix`
takes a photo without a location), `nano`, `geo`, `deep`, `turnstile`, `accounts` and `own_reader` (our own sign reader
works beside Google's). Only offer available features; a missing flag means no. Fake mode never earns a live verdict.
With the [bot check](photo-fixer.md#bot-check) on, every photo needs its own proof. API replies use `Cache-Control: private, no-store`.

`out_of_checks` is `true` while no photo gets a check: the day's limits are reached, or Google has answered that our
account can't pay. The app then says so and sends no photo.

## `POST /v1/fix`: one photo end to end

The owner's design (Dec 20, sped up Dec 21): the server fixes the photo. A fast model boxes the
clues (no location guess) in the whole photo and in four close-ups of it, and our own reader adds the signs
and codes it missed. Then **Gemini Decision 2 decides** in one call which parts give the
place away (those boxes and, at Strong and Max, a 4 x 4 grid) and what each should become:
given a stand-in, swapped for a look-alike, or removed (a part of the grid, where nothing has been named, is
only restyled). It also picks one far-away look-alike place
the scene already resembles, and every stand-in (street names, plate format, sign style, the
language of other notices) follows that one place so the decoys agree. **The image model
(Nano Banana, `BYP_EDIT_MODEL`) edits all of those parts at once**, each on a small crop (up to four signs that
are far apart share one picture), and we paste back just what changed there, so the rest of the photo stays as it was. There are no checks in between:
one full check runs at the end, and only if it fails does the fix go round again (at most twice
more, `BYP_FIX_EXTRA_ROUNDS`, and not once five minutes are over, `BYP_FIX_MAX_S`). What can still be read
changes in every round, parts of the scene only where that can help: at Normal not once Decision 2 finds the town on
a copy with all of them covered (`BYP_VIEW_TELLS_CUTOFF`), and at Strong in the first two rounds. A refusal, safety block or error stops it and never passes. At Normal, a
photo that already passes and has no sign, plate or code to change goes back as it came: `fixes` is empty.
So does one with nothing in it but its view, which Normal keeps (see `level`).

**How the check judges a photo** (default, `BYP_ATTACK_MODE=decisions`): no model guesses where
the photo is. Decision 2 answers whether the place is searchable from the photo's clues, to the
town and to the exact street or building, and picks the most likely town and street out of the
real nearby ones. The band comes from that evidence:

| Band | When |
|---|---|
| `block` | GPS in the file; a readable street sign, house number or address text; a name the map confirms nearby; Decisions picks your street, or one right beside it, above chance; or Decisions says the exact street or building is searchable |
| `town` | Decisions picks your town, or a neighbour within 3 miles, above chance, or says the town is searchable; a strong yes on searchable signage; a number plate, pole tag, ticket or QR code that can still be read; readable address text the map can't place near you |
| `far` | none of the above |
| `unknown` | the clue finder, our own reader, Decisions or the map gave no answer, there was nothing nearby to compare with, or the file still has what was erased from the picture: never a pass |

The check zooms in, as an attacker would (`byp/providers/zoom.py`). A model spends the same number of
tokens on any picture, so a sign across the road is easily lost in one look at a whole photo. All five
looks run at the same time and all have to answer, or the photo is `unknown`. So that one stuck request
doesn't cost somebody their check, a look (or a question to Decisions) that hasn't been answered after
10 seconds is asked a second time, and the first usable answer counts (`BYP_ASK_AGAIN_S`, 0 for never).
`BYP_ZOOM=0` goes back to one look. The photo handed back is at most 2,048 px on its longer side
(`BYP_EXPORT_LONG_EDGE`), the size that was checked: a sharper copy could show what we never saw.

Signs whose words are the same in every town (STOP, ONE WAY, NO PARKING, HAPPY BIRTHDAY) are not
clues: they are not listed, looked up or changed (`byp/names.py`).

On by default (`BYP_SERVER_FIX=0` turns it off). `BYP_FIX_ENGINE=fill` switches to the earlier
find-and-fill flow (`fix/flow.py`), which needs no image model. A live run on the porch sample
took about 40 to 50 seconds on Dec 21 (one to two minutes before the speed-up). A photo costs about 1 cent
with nothing to hide, 6 with one house number and 12 for the porch
([how we know](../pilot/README.md#what-a-photo-costs)).

It runs live from a cloud container too, because the open map files can be read there. For a made-up place,
`scripts/dev_server.py` takes a fixed town list (see its docstring).

Multipart form:

| Field | Notes |
|---|---|
| `image` | the original photo; JPEG, PNG or WebP (HEIC if the server has the `heic` extra), not animated, at most 15 MB and 51 MP, its longer side at most 64 times the shorter one. Only 2,048 px of its longer side are ever used, so the app can shrink it to that first |
| `lat`, `lon` | the phone's live location. Leave both out for a photo that wasn't taken where the person stands: it is fixed but [not scored](#a-photo-without-a-location) |
| `consent`, `age_18_plus` | both `true` |
| `consent_original` | `true`; the user agreed to send the **unfixed** photo. Ask for it separately |
| `compare` | `true` also checks the original, for the "before" result. Before and after count as [one weekly result](#two-results-a-week) |
| `mode` | `photo` (default) or `screenshot` |
| `level` | `normal` (default), `strong` or `max`: how hard the fix works. Normal changes every sign, plate and code, road paint, and whatever else Decisions says gives the place away, but keeps the view: a hill, trees, a house or a landmark larger than 3% of the photo stays (`BYP_EDIT_MAX_SCENE`), and with a hill, trees or a landmark like that all the trees, hills and houses do. Where they are all smaller, they change only if the photo doesn't pass with them. Strong always changes the scene too: everything the clue finder pointed at (regional trees, hills, towers, distinctive houses, yard decorations) and parts Decisions is less sure of; Max looks finer, allows bigger edits, takes a round more and, where the server runs the searching attacker, must beat it too |
| `stream` | `true` streams the answer: progress lines, then one `result` line (below) |
| `visit` | optional: 32 hex digits, drawn at random whenever the app opens. Photos sent with the same ones get the same [made-up names, numbers and plates](#how-stand-ins-are-made-edit-engine). They are never logged or stored |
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

- `photo` is a JPEG data URL. The app checks the JPEG frame, metadata and decodability before display.
- Only the bytes actually checked can carry a pass. Lettering uses a spare round. If it fails, the
  server returns the earlier checked fill. With no rounds left the sign stays blank.
- `box` is `[x0, y0, x1, y1]` from 0 to 1. For `samples.ts` rects, multiply by 100:
  `x = x0`, `y = y0`, `w = x1 - x0`, `h = y1 - y0`.
- `hidden_data` describes the photo that was sent. All of it is gone from `photo`.
- `action` is `filled` (blanked or removed) or `swapped` (a look-alike). `reason` is `too_big`,
  `still_found` (the last attack still pointed there, or it is a NO PARKING sign that
  [had to stay as it was](#how-stand-ins-are-made-edit-engine)) or `part_of_the_scene`: Normal left it in because it
  is the view. A view or a NO PARKING sign that stayed is listed whatever the check says, also beside a pass, because
  another AI may get further with it. Strong changes the view.
- `fixes` only lists parts that look different now. What the image model brought back as it was, a second and firmer
  try included, is in `not_fixed` as `still_found`, and gets no `fixed` line. A sign that comes back as it was is
  lettered once more and then made plain, also if nobody can read it. What counts is the part that no other sign
  covers. A sign that had our words already may come back with them. A tile that changed because of its look,
  and that nobody named as a clue, is left out of both if nothing came of it.
- `before` is `null` unless `compare` was `true` and `after` has a score.

With `stream=true` the answer is one JSON object a line. Send `Accept: text/event-stream`, as the app
does, and each comes as an event (`data: {...}`). Without it they are plain lines (`application/x-ndjson`),
and Modal may hold those back until the answer is complete:
[it only promises to pass events on as they come](https://modal.com/docs/guide/streaming-endpoints).
Progress lines carry clue kinds and boxes only, never text:

```json
{"type": "found", "clues": [{"kind": "street_sign", "box": [0.02, 0.21, 0.38, 0.28]}, {"kind": "skyline", "box": [0, 0.3, 1, 0.5], "stays": true}]}
{"type": "fixed", "kind": "street_sign", "box": [0.02, 0.21, 0.38, 0.28]}
{"type": "checking"}
{"type": "result", "request_id": "...", "photo": "...", "...": "the fields above"}
```

`stays` marks what Normal leaves in as part of the view: no `fixed` follows for it, and the answer lists it under
`not_fixed`. `fixed` comes as soon as a part is painted, while the others are still being worked on. `checking` starts
the attack on the fixed photo. If something still shows and can change, `{"type": "again"}` starts another round,
with its own `fixed` and `checking` lines. Several lines can come together, so the app gives each its moment on the
screen (`web/src/lib/pace.ts`). Skip a type you don't know.

An error after streaming started ends with `{"type": "error", "detail": "..."}`. With `"status": 503` in it, we are
out of checks (see [Errors](#errors)), so don't offer to try again. The image model can
be quiet for a minute, so the server sends an empty line every 10 seconds to keep the connection
open: skip those. If the phone disconnects, the fix stops and what it didn't spend is given back.

### A photo without a location

A photo is only scored against the phone's live location, so one from a trip, or one somebody was sent,
comes without `lat` and `lon`. It gets the same edits, rounds and progress lines, and this answer:

- `before` is `null`, also with `compare`.
- `after` has `band: "unknown"` and `passed: false`, and `reasons` starts with `no_location`.
- **`no_location` as the only reason means the photo is fixed and the check found nothing in it.** Say
  "not scored", and name what `not_fixed` lists. Any other reason beside it means the fix isn't complete: something can still be
  read (`readable_location_text`, `readable_code`, `name_lookup_unknown`) or searched for
  (`searchable_town`, `searchable_spot`, `checklist_*`), or a part of the check gave no answer
  (`clue_finder_*`, `own_reader_unanswered`, `scorer_*`, `searchable_unanswered`). `not_fixed` then lists what was
  still found, too.

Nothing is looked up on a map, and nothing in the answer says whether the photo fits a place, so it uses
none of the photo's two weekly results. The hourly limit, the bot check, consent and the daily limits
apply as always. Sending only one of `lat` and `lon` is an error. It needs the edit engine and the
default attack mode; `anywhere` in `/healthz` says whether the server can do it.

### Two results a week

A photo gets two scored results a week, so that nobody can try one photo against place after place. The
limit is on results, not on fixes: a photo is fixed every time.

- A result is used up when it is there to be sent. With `compare`, the result from before the fix is about
  the same place, so it comes with the one after it and costs nothing extra. Somebody whose photo still
  shows something can try a stronger `level` and see whether that worked.
- When both are gone, `reasons` starts with `no_checks_left` and `before` is `null`. Read it like
  `no_location`: on its own it means fixed, not scored.
- When part of the check gave no answer, `reasons` starts with `no_answer`. After it come the part that
  failed (`clue_finder_*`, `own_reader_unanswered`, `scorer_*`, `searchable_unanswered`,
  `name_lookup_unknown`) and anything that can still be read. On its own it means we couldn't look up how many results the photo has left. **A check like
  that uses nothing up, so offer to try again.** `before` is `null`. (If an earlier round of the same fix did
  get its answer, one of the two is gone.)

In all three cases `band` is `unknown` and `passed` is `false`, and nothing in the answer or the progress
lines tells whether the photo fits the place it was sent with. `/v1/check` and the other engines still take
a result before they start, and answer 429 when there is none left.

## `POST /v1/check`: check an already-fixed photo

Fields and response are in the [team guide](team-guide.md#the-check-api). Send `ocr_texts` as
a JSON array of up to 60 strings of at most 120 characters. Include remaining readable evidence only.
`deep=true` asks for a searching attack after a passing pre-screen. `geo=true` checks GeoCLIP's
top three guesses on the exact upload and [three social re-encodes](photo-fixer.md#geoclip). A nearby guess can fail early
with `tested_against=local`. A pass still requires the normal check.

`business_searchable` means the blind Maps probe cited the name. `confirmed_clue` covers a
nearby match. `business_lookup_unknown` means the name checks were inconclusive, and
`name_lookup_unknown` that the map couldn't be asked about a name in the photo. `own_reader_unanswered`
means that the sign reader on our own server gave no answer. `readable_code` is a
number plate, pole tag, ticket or QR code that can still be read. None of these
reasons permits a pass. Neither does `erased_in_file`: the picture has parts that nobody can see, see-through or nearly,
and they still have colours, so what was erased there may not be gone. Compression leaves colours there in every lossy
WebP. Flatten it (a JPEG has no see-through parts) and check that file. Missing
guesses, incomplete town or street distributions
(`town_score_*`, `street_score_*`) and partial
checklists cannot pass either. See [business checks](photo-fixer.md#business-names).

## `POST /v1/enhance`

An optional edit of the already cleaned JPEG. Send multipart form data. The endpoint does not
take a location, evidence strings or a custom prompt.

| Field | Required value |
|---|---|
| `image` | Clean JPEG up to 2,048 pixels per side and the upload size limit |
| `age_18_plus`, `consent`, `consent_edit` | All `true` |
| `nano`, `geo` | At least one `true`. If both, the masked repair happens first. |
| `box` | For `nano`, a JSON array `[left,top,right,bottom]` in [0,1]. The padded area must fit within 15% of the photo and leave context for a square crop. |
| `turnstile_token` | Required when the server enables Turnstile |

The response is an unscored `image/jpeg`. Verify the frame, surrounding scene and zoomed text,
then send those exact bytes through `/v1/check`. Keep the local copy on failure. This request
uses the hourly and spend limits but does not consume a scored result.

## `POST /v1/spot`: the spot-the-edit test

Only there while a deploy comes with [the test](../pilot/README.md#can-people-see-the-edit), whose page is at `/spot/`.
The page doesn't know which photo of a pair we edited. It hands in which one somebody picked:

```json
{ "test": "0123456789abcdef0123456789abcdef", "picks": [{ "pair": "3f9a1c", "photo": "5e884898da28.jpg", "seconds": 7 }] }
```

`test` is a random number that the page makes for one person's go. The answer is `{ "saved": 1 }`, or 503 when the
picks couldn't be saved. Then the page hands them in again, and a pick that we already have stays as it was. We keep
the number, the pair, right or wrong, the seconds and the day, and nothing else about anybody.

`POST /v1/spot/answers` takes the same body with all the picks of a go, and saves nothing. For each pick it says which
photo of the pair is `edited`, whether that one was only `blurred`, what we `changed` and whom to `credit`. While pairs
of the go are missing, it answers 400.

## Accounts

Logging in with a six-digit code sent by email (`pilot/byp/accounts.py`). Off unless `BYP_ACCOUNTS=1`; `accounts`
in `/healthz` says which. All four are `POST` with JSON.

| Route | Send | Get |
|---|---|---|
| `/v1/login/code` | `email` | `sent: true`, whether or not the address has an account |
| `/v1/login` | `email`, `code` | `status`: `wrong`, or `ok` or `new` with `session` and `ends` (seconds since 1970) |
| `/v1/account` | `age_18_plus: true`, and the session of a `new` login | `status: ok` with the session to keep, for 30 days |
| `/v1/account/delete` | the session | `deleted: true` |

A session goes in the `Authorization` header (`Bearer ...`). 401 means log in again, 429 too many codes or tries,
and 503 that Supabase didn't answer: nobody is let in without the limits. An hour allows 5 codes and 10 tries for an
address, and 10 codes and 30 tries for a device. The whole site sends 200 codes a day at most (`BYP_LOGIN_*`).

Supabase Auth keeps the email address and that the person said they are 18 or older. An address that was sent a code
is kept there even if the person never finishes. Saved photos are not sent. A session is signed, not stored: logging
out forgets it on that device only, and changing `SUPABASE_SECRET_KEY` ends them all.

The owner [confirmed the live migrations](status.md) including `20261222060000_login_limits`.
Do not rerun them. A new project needs the login limits schema before enabling accounts.

Leave login off until the adult account owners complete the email setup.

1. The Supabase owner sets up an email sender under Authentication > Emails > SMTP settings. Supabase's
   own sender only writes to members of the team a few times an hour.
2. The same owner puts `{{ .Token }}` in the "Magic link" and "Confirm signup" templates, removes the links
   and sets the code length to 6 and lifetime to 10 minutes under Authentication > Providers > Email.
3. When ready to enable login, the Modal owner adds `BYP_ACCOUNTS=1` to `byp-pilot` and
   [restarts the server](team-guide.md#deploy-the-server).

## Showing the result

| `band` | `passed` | Say |
|---|---|---|
| `block` | false | An AI could find your block |
| `town` | false | An AI could find your town |
| `far` | true | The AI was far off |
| `far` | false | Not a pass: the AI couldn't place it, but clues are still there |
| `unknown` | false | We couldn't check this photo. If `no_location` or `no_checks_left` is the only reason: fixed, not scored |

Go by `passed`, not by `band` alone. Never say "safe", and never show a distance or a guess: the
server doesn't send either.

## Errors

| Status | Meaning |
|---|---|
| 400 | bad file, a picture that is all white or all black (Safari can fail to draw the photo it sends), missing consent, bad location, or a request that is too large: more than a 15 MB photo and a little room for its fields, or 64 KB where no photo belongs |
| 403 | under 18, or the bot check failed |
| 404 | Requested edit or server fixer is disabled |
| 408 | The request took longer than 90 seconds to arrive |
| 422 | Invalid fields. The error never echoes submitted values. |
| 429 | Hourly limit reached. From `/v1/check` also: this photo has had its two results this week. With a `Retry-After` header: four requests from this address are still arriving, so try again in a minute |
| 500 | Something broke that we didn't expect. Our log has the kind of error and where in our code, never its own words |
| 502 | Our fault, and worth another try: the bot check, or the count of a photo's weekly results, gave no answer |
| 503 | Out of checks: the day's limits are reached, or our Google account can't pay. Once it couldn't, no photo is let through for ten minutes. Also: provider unavailable, or output could not be verified. Keep the local copy without awarding a pass. |

## Running the app against the server

`web/` calls the server when it is built with `VITE_API_BASE_URL`: the server's address, or `/`
when the server also serves the app (set `BYP_WEB_DIR` to `web/dist`; `pilot/modal_app.py` does).
It uses two routes: `/healthz`, asked when somebody picks a photo or opens a page to log in, and `/v1/fix` with
`stream=true` once they agree. It sends `compare=true` with a location, and neither without one. The consent step covers
`consent_original` and `age_18_plus`, and the image is a copy drawn again without the file's own data.
See [how a photo gets fixed](photo-fixer.md).

```bash
cd web && npm ci && VITE_API_BASE_URL=/ npm run build
cd ../pilot && BYP_PROVIDERS=fake BYP_WEB_DIR=../web/dist uvicorn byp.app:app   # open localhost:8000
```

### How stand-ins are made (edit engine)

An edited NO PARKING notice must still read exactly NO PARKING. It loses the local schedule and
other identifying details. If the editor can't do that in two tries, the real sign goes back as it was: a blank
or another restriction could mislead somebody. It is listed as `still_found`, with no `fixed` line, and the check
that counts looks at the photo with the real sign in it. The rest of the photo is fixed as usual.

A ban that hangs in front of another sign is a sign of its own: neither takes on the other's words. A close-up
of the ban can show a piece of the sign above it, so our own new names there and stray letters don't count against
it.

Street signs, house numbers and plates get made-up text. A plate that names its street, too, gets both from
us, and the image model is asked to replace all of its lettering: asked for other digits, it would leave the
street. So it is on a letterbox with a family's name, and on a plate with a second number (4821 OPEN 24 HOURS).
Only beside fixed phrases like US MAIL does it change the digits alone, because almost any other word can be a name
there (MAY 4821). If a plate turns out to say more than its number, the second try letters all of it. The 2 of
4821 APT 2 may stay, but not the 7 of 7 HOLLOWAY RD 28801.

Other signs, such as yard and business signs, get made-up wording, or everyday words (WELCOME) in two cases.
While the map isn't answering, because it has to say that no such place is near before made-up wording may
stay. And on a sign in another script, such as Greek or Japanese, because wording made up in that script would
still tell the country. Wording never stays if either of our two readers sees an address, a phone number, an
e-mail address or a website in it. Every country writes those in its own way, so any number counts, unless the
rest is found on signs everywhere (2 HOUR PARKING) or it tells the time (OPEN 24 HOURS, SUNDAY WORSHIP 10 AM). A
house number that we made up may show from beside the sign, but not in front of a street that the image model named.

Lettering is done on its own enlarged crop. Every crop takes in a little more of the photo until it has one of
the fourteen shapes the image model makes pictures in: a picture of any other shape can come back stretched,
with its lettering beside the sign. A misspelled or garbled decoy is kept; it is only rejected when either of
our two readers sees the real text, any one name or number of it or something close to it, when there is
another script than ours on it, when it is unreadable to judge, when a code on it still scans, or (for street
signs) when it names a street that exists within 25 miles.

Words are compared one by one, and one letter in four may differ. What stands on signs everywhere is a name,
too, in front of a street type (CHURCH ST) and beside another such word (PARK CITY), and a number is somebody's
door there, however short. A number or a name that nobody had seen before, beside our lettering or among the
words that the image model chose, is looked up in the original. What hangs on doors and beside street signs in
any town (NO JUNK MAIL, SNOW ROUTE) doesn't count. `names_on` in `names.py` tells the two apart: DEER PARK is a
name, DEER XING isn't. Beside a house number it is stricter, because WEST can be a family. So it is at a gate and
on a shop without a name of its own, such as VILLAGE CROSSING or THE GARAGE.

The image model is told to leave plain words as they are (BAKERY, LEASING OFFICE, FOR SHERIFF), and beside a
made-up name they may stay. `wording.py` lists the words that name nobody and no place. Words that can be a name as
well may only stay in phrases that say what the place is: on a gate the PARK of KESTREL PARK may, but not the LAKE CITY
of KESTREL PHARMACY LAKE CITY. On a shop, in a yard and behind PASTOR, a PARK is taken for somebody, as in JANE PARK.
Where a sign has room for a second place (behind a PLAZA or a THE, in front of a name, and on every sign with two
names), trades count as names, too, like the PIZZA INN of KESTREL PLAZA PIZZA INN. So does every word that isn't in
these lists, like the HARVEST of HARVEST CAFE. If it was harmless after all, the sign gets a second picture, with an
everyday word like WELCOME.

A rejected decoy is retried once with a shorter name, unless another sign shows that street too, and only then made
plain. The check runs meanwhile. If it finds something and a sign was changed again after that, it looks once
more, at the photo as it goes back. The check is stricter about notices. If it takes a DEAD END under our
lettering for a clue, the sign is lettered once more, and made plain if the words are still there.
Signs that touch, such as two blades on one post, share a picture, so they are lettered again, or made plain,
together. A parking ban is laid on after the other signs and stays off them, because its picture, like the
real one, can still show what they said.

When a reader gives no answer, nobody could judge other lettering either, so none is bought: the reader at
Google is asked once more after five seconds, and without an answer the signs of that round are made plain.

Decoy street names are real ones that many towns have, and that at least 90 of 100 American homes still don't have
within 25 miles. To somebody who knows this code, a name also says that the user has none near
([what that gives away](made-up-names.md)). The sign blade is also repainted in the look-alike place's plain style (a
city's own sign shape or emblem gives it away), and words painted on the road are worn off. A plate is repainted too,
in that place's plain design and number pattern: with only its characters changed, its design would still name the
state.

One photo keeps one cast of decoys (`fix/cast.py`): the same real street, number or plate becomes the
same made-up one everywhere in it, two real streets never become one, and each sign on a corner post
knows its neighbour's name. Clues that disagree would tell an attacker which of them were changed.
So the photos of one visit share a cast, too: each stand-in is drawn from the app's random number (`visit`) and what
the sign really says. The server needs no memory for that, and without the number, which nobody keeps, a made-up
name can't be traced back. A sign that is read differently in the next photo, or that nobody can read, gets another.
Street names are picked from all the free ones with equal odds, and when the map can't say
which are free, the sign gets words that name no street (PRIVATE ROAD) instead of a blank.

A photo sent without a location has no map to ask. Its street signs get one of seven names that are each
found in more than 4,000 US cities (Main, Second, Oak, Elm, Pine, Church and Maple St), picked at random
and never close to a name in the photo, so the name says nothing about where the photo is from. Beside a
house number a sign gets PRIVATE ROAD instead, because a number and a common street are somebody's
address in some town. No look-alike place is picked either: the place a photo looks most like may well be
where it was taken.

The image model re-letters the original sign in the same edit that fixes the rest, so the plate,
light and typeface stay the photo's own. Every edit is kept on its own layer (`fix/layers.py`):
scenery first, signs on top, so a sign in front of repainted trees no longer undoes them.
Each edit of a round starts from the same picture, so an edit gives way to a larger one next to it, and what was
on something larger goes with it: a name on a wall that was taken out comes back as `filled`, not `swapped`.
Because the rules fail any readable sign, ours included, the check runs on a
twin of the photo in which our lettering is taken off those signs again (`fix/bare.py`). The photo handed back differs from the checked
twin only by made-up text that points nowhere: random house numbers, and street names the map
says don't exist within 25 miles.
