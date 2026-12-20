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
- One signature gradient, `#3A5BFF` to `#7A5CFF` to `#00C2FF`, once per screen: on the landing it is the slow mesh behind the hero; in the app it is the scan sweep over the photo. The landing's scan loop sweeps in ink, so the gradient stays in the hero there. No gradient text, buttons or panels.
- Verdicts are tinted chips, never traffic lights. Far off: `#E8EEFF` with `#2A3F9E` text. Your town: `#FBF1DD` with `#8A5A00`. Your block: `#FBE7E4` with `#A3261A`. Couldn't check: a plain card with ink text. No green in the interface.
- Clue markers on photos are ink badges with a white halo; changed areas are dashed deep blue (`#2A3F9E`).
- Panels are flat pale tints (blue, violet, cyan) with a 1px hairline, on the landing page only.
- Navy is a contrast band further down the landing (the privacy section), never the whole hero. Its edges are cut at the same 6 degrees as the hero band.
- No glows, coloured shadows, blobs or glass.

## Dark mode

- Navy based: page `#0A2540`, cards `#0F2D4F`, text `#F6F9FC`. The verdict tints turn deep and their text turns light, so each band keeps its hue.
- The page opens light, whatever the device says. The footer has a Light, Dark, System switch; the choice is saved on the device (`byp-theme`) and set as `data-theme` on `<html>`.
- The navy band uses the same dark tokens inside a light page (`.scheme-night`).
- Every token has a dark value in the same file. Use tokens, never raw colours, so new screens get dark mode for free.

## Type

- Inter Variable, weights 400, 500 and 600 (600 for headings only). Sentence case. No italics, no uppercase labels.
- Landing, from 1280: 72 (hero), 40 (sections), 20 (lead), 16 (body), 14 (small). 768 to 1279: the hero is 60. Phones: 40, 32, 18, 16, 14. Five sizes per screen width; the only extra is the 11px digit in a clue badge.
- The hero headline is tight: -0.04em at 72, -0.035em at 60.
- Eyebrows: a short label over a heading, 14 semibold, secondary ink, sentence case. The hero's sits in a white pill with a hairline.
- App: 24 headlines on phones, 40 on desktop; 16 body; 14 small.
- One-sentence subheads and captions have no full stop. Two sentences keep both.
- Tight negative tracking only on 24px and up. Numbers use tabular figures.

## Layout

- Container 1344, 48 side padding (24 on phones). The landing alternates text in a third with a rounded panel in two thirds.
- The hero shows the product as layered cards at real size: the found screen at the back, the fixed result in front, offset down and right, and a small hidden-data card. Cards may cover only empty parts of the card behind (every clue sits in the photo's upper half).
- The app: on desktop the photo fills the left column and the words and actions sit centred beside it; on phones they stack, with the actions in a bar at the bottom.
- One primary action per view, at most one secondary beside it.
- Photos fit under a height cap at their own ratio.

## Shape and space

- 4px spacing scale. Generous white space between sections (96 to 128 on the landing).
- Radius 12 to 16 for cards, panels and photos; 8 for controls; full for pills and chips. The phone frame is a physical object and keeps its own corners.
- 1px hairline borders (`--hairline`) mark cards on cards.
- Soft navy shadows: `--shadow-card` on small raised pieces (pills, chips), `--shadow-deep` (two long layers) on product cards that float over the hero and the panels, `--shadow-float` on dialogs and menus. Panels stay flat.
- Angled edges: the hero band's bottom and the navy band's top and bottom rise 10.5vw across the page, a 6 degree cut, drawn with `clip-path` so nothing inside is skewed.

## Components

Buttons (`primary`, `onBlock`, `secondary`, `ghost`, `link`; sizes `sm`, `md`, `lg` for the landing, `tall` for app actions), HoverArrow, Reveal, Checkbox, Switch, RadioGroup (theme switch), Accordion, ResponsiveSheet (dialog on desktop, drawer on phones), Toaster, VerdictChip, BandMark, BandDial, PhotoSlot, ClueOutline, ScanSweep (signature or ink), CompareSlider, Findings, StepList, PhoneFrame. See `components.md` for where each comes from.

## Motion

- The scan and the verdict: the sweep while a scan runs, clue outlines appearing, the chip's letter roll when the band changes.
- The hero mesh drifts, 22 to 34 seconds a pass, transform only.
- Scroll reveals: a 16px rise and fade, 700ms, once, only for what starts below the fold, so nothing in the first view blinks.
- Hover: a chevron grows a tail and steps right on primary links and buttons; colour on links; a 0.98 press.
- One curve, `cubic-bezier(0.22, 1, 0.36, 1)`, plus an in-out curve for the sweep and the drift. Animate transform, opacity and colour only. Under reduced motion the mesh holds still, nothing is hidden for a reveal and the sweep isn't drawn. Details in `motion-spec.md`.

## Empty photo slots

A plain surface at the photo's ratio with no text inside. What goes there is in `data-slot` and `assets.md`.
