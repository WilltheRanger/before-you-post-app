# Before You Post · design system

The working rules for anyone adding screens. Values live in `src/styles/globals.css`; this page says how to use them. The palette and style are the owner's pick (Dec 20), described in `design-brief.md`.

## Product rules the UI must keep

- Show bands in words only: found your block, found your town, far off, or we couldn't check. Never the AI's guess, a distance, a map pin or the AI's own words. Never call a photo "safe". A check that didn't finish never reads as a pass.
- Fixes swap or fill; nothing is ever blurred or blacked out.
- Consent before any photo leaves the phone, with 18+ confirmation.
- Credit OpenStreetMap wherever map data is used.

## Colour

- Ink `#0A2540` for text and dark surfaces, paper `#F6F9FC` for the page, white cards. A cool neutral ramp between them: page, card, raised, sunken; text in three roles (primary, secondary, muted).
- One accent, blue `#3A5BFF`, for buttons and links only. It covers a few percent of a screen.
- One signature gradient, `#3A5BFF` to `#7A5CFF` to `#00C2FF`, in one place: the scan sweep, wherever a scan runs (the landing's scan loop and the app's checking step). Nowhere else: no gradient text, buttons, panels or backgrounds.
- Verdicts are tinted chips, never traffic lights. Far off: `#E8EEFF` with `#2A3F9E` text. Your town: `#FBF1DD` with `#8A5A00`. Your block: `#FBE7E4` with `#A3261A`. Couldn't check: a plain card with ink text. No green in the interface.
- Clue markers on photos are ink badges with a white halo; changed areas are dashed deep blue (`#2A3F9E`).
- Panels are flat pale tints (blue, violet, cyan), on the landing page only. The hero block is the pale blue.
- No glows, coloured shadows, blobs or glass.

## Dark mode

- Navy based: page `#0A2540`, cards `#0F2D4F`, text `#F6F9FC`. The verdict tints turn deep and their text turns light, so each band keeps its hue.
- It follows the system setting. The footer has a System, Light, Dark switch; the choice is saved on the device (`byp-theme`) and set as `data-theme` on `<html>`.
- Every token has a dark value in the same file. Use tokens, never raw colours, so new screens get dark mode for free.

## Type

- Inter Variable, weights 400, 500 and 600 (600 for headings only). Sentence case. No italics, no uppercase labels.
- Landing, desktop: 60 (hero), 40 (sections), 20 (lead), 16 (body), 14 (small). On phones: 40, 32, 18, 16, 14. Five sizes per screen width, phone mock-ups included.
- App: 24 headlines on phones, 40 on desktop; 16 body; 14 small.
- One-sentence subheads and captions have no full stop. Two sentences keep both.
- Tight negative tracking only on 24px and up. Numbers use tabular figures.

## Layout

- Container 1344, 48 side padding (24 on phones). The landing alternates text in a third with a rounded panel in two thirds.
- The app: on desktop the photo fills the left column and the words and actions sit centred beside it; on phones they stack, with the actions in a bar at the bottom.
- One primary action per view, at most one secondary beside it.
- Photos fit under a height cap at their own ratio.

## Shape and space

- 4px spacing scale. Generous white space between sections (96 to 128 on the landing).
- Radius 12 to 16 for cards, panels and photos; 8 for controls; full for pills and chips. The phone frame is a physical object and keeps its own corners.
- 1px hairline borders (`--hairline`) mark cards on cards.
- Soft navy shadows: `--shadow-card` on raised cards and the white button on a colour block, `--shadow-float` on dialogs and menus. Photo slots and panels stay flat.

## Components

Buttons (`primary`, `onBlock`, `secondary`, `ghost`, `link`; sizes `sm`, `md`, `lg` for the landing, `tall` for app actions), Checkbox, Switch, RadioGroup (theme switch), Accordion, ResponsiveSheet (dialog on desktop, drawer on phones), Toaster, VerdictChip, BandMark, BandDial, PhotoSlot, ClueOutline, ScanSweep, CompareSlider, Findings, StepList, PhoneFrame. See `components.md` for where each comes from.

## Motion

Motion is only for the scan and the verdict: the sweep while a scan runs, clue outlines appearing, and the chip's letter roll when the band changes. Nothing enters, floats or reveals on scroll. Interaction feedback stays: a 0.98 press, colour on hover, sheets opening. One curve, `cubic-bezier(0.22, 1, 0.36, 1)`, plus an in-out curve for the sweep. Animate transform, opacity and colour only. Everything stops under reduced motion. Details in `motion-spec.md`.

## Empty photo slots

A plain surface at the photo's ratio with no text inside. What goes there is in `data-slot` and `assets.md`.
