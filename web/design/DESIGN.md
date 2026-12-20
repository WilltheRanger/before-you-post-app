# Before You Post · design system

The working rules for anyone adding screens. Values live in `src/styles/globals.css`; this page says how to use them.

## Product rules the UI must keep

- Show bands in words only: found your block, found your town, far off. Never the AI's guess, a distance, a map pin or the AI's own words. Never call a photo "safe".
- Fixes swap or fill; nothing is ever blurred or blacked out.
- Consent before any photo leaves the phone, with 18+ confirmation.
- Credit OpenStreetMap wherever map data is used.

## Colour

- One neutral ramp, warm like paper: page, card, raised, sunken; text in three roles (primary, secondary, muted).
- One accent, street-sign green, for primary actions and focus. It covers a few percent of a screen.
- Bands are semantic and appear only on verdicts: block red, town amber, far green.
- Panels are flat map tones (sky, sage, sand, dusk), on the landing page only.
- No gradients, glows, coloured shadows, blobs or glass.

## Type

- Inter Variable, weights 400, 500 and 600 (600 for headings only). Sentence case. No italics, no uppercase labels.
- Landing, desktop: 60 (hero), 40 (sections), 20 (lead), 16 (body), 14 (small). On phones: 40, 32, 18, 16, 14.
- App: 24 headlines on phones, 40 on desktop; 16 body; 14 small.
- Tight negative tracking only on 24px and up. Numbers use tabular figures.

## Layout

- Container 1344, 48 side padding (24 on phones). The landing alternates text in a third with a rounded panel in two thirds.
- The app: photo stage left, words and actions right on desktop; stacked on phones with the actions in a bar at the bottom.
- One primary action per view, at most one secondary beside it.
- Photos fit under a height cap at their own ratio.

## Shape and space

- 4px spacing scale. Radius: controls 8, cards 12 to 16, panels 20.
- Shadows: none on cards and slots; the phone frame and white button on a colour block get a faint one.

## Components

Buttons (`primary`, `onBlock`, `secondary`, `ghost`, `link`; sizes `sm`, `md`, `lg` for the landing, `tall` for app actions), Checkbox, Switch, Accordion, ResponsiveSheet (dialog on desktop, drawer on phones), Toaster, VerdictChip, BandMark, BandDial, PhotoSlot, ClueOutline, CompareSlider, Findings, StepList, PhoneFrame. See `components.md` for where each comes from.

## Motion

One curve, `cubic-bezier(0.22, 1, 0.36, 1)`; 140ms press, 200ms menus, 420ms entrances. Animate transform, opacity and colour only. One showpiece per page (the scan loop on the landing, none in the app). Everything stops under reduced motion. Details in `motion-spec.md`.

## Empty photo slots

A plain surface at the photo's ratio with no text inside. What goes there is in `data-slot` and `assets.md`.
