# Assets

Round 4 (Dec 20): the owner asked for real visuals on the landing instead of empty slots. Stock sites were tried first, but Unsplash turns away automated visitors, so the sample photos were made for this project with an image model. Every place, name, number and person in them is made up, and the footer says so.

## Sample photos

All in `src/assets/photos/`, WebP, no metadata. Original and fixed versions share the same framing, so only the pixels inside each clue change.

| File | Size | Used in | What it shows |
|---|---|---|---|
| `porch.webp` | 928 × 1152 | hero loop, app flow (porch sample), start tile | A front porch at dusk: a brass house number by the door, a street sign at the corner, towers on the skyline. The number, the street and the city are fictional. Retouched after review: no glare on the sign, a sharp plaque |
| `porch-fixed.webp` | 928 × 1152 | hero wipe, compare slider | The same photo after the quiet fix: another house number and street name, skyline kept |
| `pass.webp` | 928 × 1152 | "See it the way an AI does" scan loop, app flow (pass sample), start tile | A paper boarding pass for a made-up airline on a café table: barcode, passenger name, flight route and booking code |
| `pass-fixed.webp` | 928 × 1152 | "Checked again after the fix", app flow (pass sample) | The same pass with a stand-in name, route, booking code and barcode |
| `sign-before.webp`, `sign-after.webp` | 704 × 216 | "Believable stand-ins" | 2× crops of the street sign, original and fixed, glare painted out |
| `number-before.webp`, `number-after.webp` | 504 × 300 | "Believable stand-ins" | 3× crops of the house number, original and fixed, cut from a sharper 4× redraw so the digits read cleanly |

Clue boxes for each photo are in `src/lib/samples.ts`, as percentages of the photo (the pass's boxes are turned to follow the paper, and their badges sit on different sides so none touch).

The round 4 review found a bright glare on the street sign and a soft plaque whose number misread in the crop. Both were fixed with the same image model: it redrew the sign face and the plaque, and only those pixels were laid back into the photos and crops, lined up to the original, so nothing else in the frame moved.

## Drawn in code

| Asset | Where |
|---|---|
| Ride app screenshot, original and fixed (390 × 844) | `components/product/ride-screen.tsx`: the "Swapped, not blurred" phone, the ride sample in the app, its start tile |
| Phone frame, status bar | `components/product/phone.tsx` |
| Band mark (three rings), band dial | `components/brand/band.tsx` |

## Logo set

The Comma, from the logo thread's set (`/mnt/project-files/logo/`, not in the repo): `components/brand/logo.tsx`, and in `public/` the favicon (SVG and ICO at 16, 32, 48), the Apple touch icon, 192 and 512 icons, a maskable 512 and `site.webmanifest`.

## Libraries

| Asset | Source | License |
|---|---|---|
| Inter Variable | `@fontsource-variable/inter` 5.3.2 (npm) | SIL Open Font License 1.1 |
| Icons | `lucide-react` 1.94.0 | ISC |
| Map credit | text "Map data © OpenStreetMap contributors" on the result screen and in the footer | ODbL attribution |

No stock photos, illustrations or 3D models are used.
