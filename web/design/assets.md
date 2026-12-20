# Assets

The owner asked for a wireframe with images left blank where they can't be made. So every photo is an empty slot: a plain surface at the photo's exact ratio, the layout's radius, and no text inside. What belongs in each slot is kept in its `data-slot` attribute and listed here.

## Empty slots and what fills them later

Shoot these with the team's own phones in a public place that is nobody's home, so the demo never shows a real address. Keep the originals out of the repo if they contain anything personal.

| File (planned) | Ratio | Used in | What it shows |
|---|---|---|---|
| `public/samples/porch.jpg` | 4:5 | hero phones, scan loop, compare slider, app flow | A front porch at dusk with a brass house number by the door, a green street sign at the corner, a few towers on the skyline |
| `public/samples/porch-fixed.jpg` | 4:5 | right side of every compare slider | The same photo after the quiet fix: another house number, a street that isn't near, skyline kept |
| `public/samples/pass.jpg` | 4:5 | app flow (boarding pass sample) | A paper boarding pass on a café table, PDF417 barcode lower left, passenger name and booking code legible |
| `public/samples/ride.png` | 9:19.5 | "Swapped, not blurred" panel, app flow | A ride app screenshot: map of the pickup street, driver name and photo, pickup address |
| `public/samples/ride-fixed.png` | 9:19.5 | as above | The same screenshot with every leak pointing to one decoy town |
| sample tiles | 1:1 crops | Start screen | Square crops of the three samples |

Photo brief for all of them: natural light, a phone's own camera, no filters, nothing staged to look like stock. The clue outlines are drawn by the app over the photo, so the photos themselves carry no marks.

## In use now

| Asset | Source | License |
|---|---|---|
| Inter Variable | `@fontsource-variable/inter` 5.3.2 (npm) | SIL Open Font License 1.1 |
| Icons | `lucide-react` 1.94.0 | ISC |
| Phone frame, band mark, band dial, favicon | drawn in code for this project | the project's own |
| Map credit | text "Map data © OpenStreetMap contributors" on the result screen and in the footer | ODbL attribution |

No stock photos, illustrations, 3D models or generated images are used.
