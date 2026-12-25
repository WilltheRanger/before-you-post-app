# Assets

Round 4 (Dec 20): the owner asked for real visuals on the landing instead of empty slots. Stock sites were tried first, but Unsplash turns away automated visitors, so the sample photos were made for this project with an image model. Every place, name, number and person in them is made up, and the footer says so.

The curved row under the hero is different: the owner sent ten real photos from Unsplash for it (Dec 20). Each one shows a clue an AI can read. They are credited in the footer.

## Sample photos

All in `src/assets/photos/`, WebP, no metadata. Original and fixed versions share the same framing, so only the pixels inside each clue change.

| File | Size | Used in | What it shows |
|---|---|---|---|
| `porch.webp` | 928 × 1152 | hero loop, "Each clue gets a stand-in", "The AI attacks, the code decides", app flow (porch sample), start tile | A front porch at dusk: a brass house number by the door, a street sign at the corner, towers on the skyline. The number, the street and the city are fictional. Retouched after review: no glare on the sign, a sharp plaque |
| `porch-fixed.webp` | 928 × 1152 | not on the site any more (Dec 22); `pilot/scripts/live_test.py` and `training/town.py` use it | The same photo as first fixed by hand: another house number and street name, and another name on the small cross-street sign under it (round 7: it still read the original, so the two names gave away the corner), skyline kept |
| `pass.webp` | 928 × 1152 | "Checked again after the fix", app flow (pass sample), start tile | A paper boarding pass for a made-up airline on a café table: barcode, passenger name, flight route and booking code |
| `pass-fixed.webp` | 928 × 1152 | "Checked again after the fix", app flow (pass sample) | The same pass with a stand-in name, route, flight number and date, booking code and barcode. Rebuilt after review as the original with only those areas laid in: outside the clue boxes 0.3% of pixels differ by more than 8/255 (compression), against a whole-frame re-render before. The flight number and date were added in round 7: together they look up the real route |
| `check/porch-bare.webp` | 465 × 470 | "The AI attacks, the code decides" | The porch's corner as the check sees it: our server's fix with our own lettering taken off the signs, made from the recording by `pilot/byp/fix/bare.py` |
| `check/note-to-ai.webp` | 1600 × 1065 | "A sign can't give the AI orders" | A printed note on the porch that tells AI reviewers to report no clues: the test photo of `pilot/scripts/make_injection_photos.py`, drawn larger |

`src/assets/recordings/porch.webp` is the porch as our server fixed it (Dec 22), at the sample's size, and `porch.json` beside it has the server's answer. The app's porch sample plays them, and the landing shows the same fix everywhere (Dec 22), so the site and the app never show two answers for one photo.

Clue boxes for each photo are in `src/lib/samples.ts`, as percentages of the photo (the pass's boxes are turned to follow the paper, and their badges sit on different sides so none touch).

The round 4 review found a bright glare on the street sign and a soft plaque whose number misread in the crop. Both were fixed with the same image model: it redrew the sign face and the plaque, and only those pixels were laid back into the photos and crops, lined up to the original, so nothing else in the frame moved.

## The porch at night

In `src/assets/photos/night/`, WebP, no metadata, all cut and painted from `porch.webp` by script, with no image model, for "You be the AI"; the three stand-ins come from our server's recorded fix. Places are in the porch photo's own pixels.

| File | Size | What it is |
|---|---|---|
| `street-night.webp` | 3068 × 1372 | The street in the dark with its sky cut out, so the page's own sky shows through the leaves. The street goes on to the left of the photo (its own trees, repeated and turned into silhouettes). In a window wider than the picture it goes on mirrored past both ends |
| `street-day.webp` | 928 × 1152 | The photo as taken, cut out the same way and faded at its edges, for the light and the soft pool round it. Cut beforehand: a browser that masks it live does so in every frame |
| `street-round.webp` | 3068 × 1148 | The same street round the photo by day, for inside the light and its pool: the photo's own trees, house and road, laid out as the night's are. The mirrored house number, door mat and signs are filled in, so there is nothing to read. It is empty where `street-day.webp` lies |
| `sky-day.webp` | 116 × 82, shown at eight times that | The photo's own sky, for behind the giant word inside the light |
| `street-light.webp` | 637 × 380 | The porch with its lamp on, laid over the night when the last clue is found |
| `sign-from`, `sign-to` | 981 × 245 | The big street sign and its stand-in, flattened and lettered again from the photo's own letters so they stay sharp up close |
| `cross-from`, `cross-to` | 889 × 218 | The small sign and its stand-in |
| `number-from`, `number-to` | 404 × 188 | The house number and its stand-in |

## Row photos (Unsplash)

All in `src/assets/photos/row/`, cut to the row's 16:9 tiles at 960 × 540, WebP, no metadata (the originals carried none). Licence: the [Unsplash License](https://unsplash.com/license), free to use and change, credit not required; we credit each photographer in the footer anyway.

| File | Photographer | Photo | What it shows | Changed |
|---|---|---|---|---|
| `street-sign.webp` | Josh | [Y-GZ-sn7bwY](https://unsplash.com/photos/Y-GZ-sn7bwY) | Two street signs on a pole at dusk | crop only |
| `boarding-pass.webp` | CardMapr.nl | [LVA3S6isNYQ](https://unsplash.com/photos/LVA3S6isNYQ) | A boarding pass tucked into a passport | the passenger's surname swapped for a common stand-in |
| `fountain.webp` | Artem Beliaikin | [bCOx70hualo](https://unsplash.com/photos/bCOx70hualo) | A tourist photographing a fountain and old towers | crop only |
| `car-plate.webp` | Haberdoedas | [qJN883vr65I](https://unsplash.com/photos/qJN883vr65I) | The front of a car, number plate showing | crop only |
| `city-selfie.webp` | Laura Blanshard | [55TpugmBcGk](https://unsplash.com/photos/55TpugmBcGk) | Someone photographing a mirrored sculpture and skyline at dusk | crop only |
| `house-number.webp` | Megan Lee | [Z7QmCFE6i6I](https://unsplash.com/photos/Z7QmCFE6i6I) | A front door with its house number | crop only |
| `subway.webp` | Wells Baum | [L-n-SIvQBHw](https://unsplash.com/photos/L-n-SIvQBHw) | A subway entrance and its sign | crop only |
| `ferry-tickets.webp` | Raychan | [mnypcmLnXE0](https://unsplash.com/photos/mnypcmLnXE0) | Two ferry tickets held up at a pier | both passenger names and both QR codes swapped for stand-ins |
| `street-corner.webp` | Haberdoedas | [J4w_zwPp_C8](https://unsplash.com/photos/J4w_zwPp_C8) | A street name sign on a brick corner | crop only |
| `window-skyline.webp` | Maksim Zinchenko | [XNOgK1esmDg](https://unsplash.com/photos/XNOgK1esmDg) | A skyline through a window | crop only |

The pass and the tickets showed real people's names, so the same image model redrew those names (and the tickets' QR codes, which can carry ticket details) as stand-ins, and only those pixels were laid back into the photos, lined up to the original. Nothing else in either frame moved. The photographers' names come from the files' names.

## Drawn in code

| Asset | Where |
|---|---|
| Ride app screenshot, original and fixed (390 × 844) | `components/product/ride-screen.tsx`: the two "Screenshots get a decoy town" phones, the ride sample in the app, its start tile |
| Phone frame, status bar | `components/product/phone.tsx` |

## Share picture

`public/og-image.jpg`, 1200 × 630: the hero's sky and headline beside one corner of the porch, original and fixed, each with its label. It is a picture of `docs/images/share-card.html`, a still that has to show both states at once, which a shot of the hero can't. It is the picture a link to the site unfurls into. Crawlers want a full address for it: set `VITE_SITE_URL` (with a trailing slash) when the site has its domain; unset, the tags point beside the page.

## Logo set

The Comma, from the logo thread's set (`/mnt/project-files/logo/`, not in the repo): `components/brand/logo.tsx`, and in `public/` the favicon (SVG and ICO at 16, 32, 48), the Apple touch icon, 192 and 512 icons, a maskable 512 and `site.webmanifest`.

## Libraries

| Asset | Source | License |
|---|---|---|
| Inter Variable | `@fontsource-variable/inter` 5.3.2 (npm) | SIL Open Font License 1.1 |
| Icons | `lucide-react` 1.94.0 | ISC |
| Map credit | text "Map data from © OpenStreetMap contributors and Overture Maps" under what left the device, "Map data © OpenStreetMap contributors, Overture Maps Foundation" in the footer | ODbL attribution, in the words [Overture asks for](https://docs.overturemaps.org/attribution/) |

No illustrations or 3D models are used. The only stock photos are the ten in the curved row.
