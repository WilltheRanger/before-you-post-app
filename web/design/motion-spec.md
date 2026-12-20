# Motion spec

Stage 3b. Signal's page moves very little: colour transitions of about 0.3s, no scroll reveals, no parallax, and one animated panel. This build keeps that restraint. Round 2 limited motion to the scan and the verdict; round 3, asked to feel more like Stripe, adds three quiet things: the hero mesh's drift, scroll reveals and hover arrows.

## Read from signal.org

`signal.org/animations/encryption-animation.svg`, a 20s SMIL loop, read frame by frame (41 frames):

| Time | What happens |
|---|---|
| 0 to 3.5s | typing dots in a bubble |
| ~3.5s | the bubble becomes a chip with a lock and ciphertext (`7a#v9^ht035v:q*`) |
| next | letters decrypt one by one into "Hey check this out!" |
| next | a locked teal image card decrypts into a photo |
| next | a reply is encrypted, then "Whoa where are you!?", dots, "New Zealand!" |
| easing | key splines `.333 0 .667 1`; moves of 170 to 330ms; staggered letter scale-ins; long holds between beats |

## Our moments

| Moment | Trigger | Element | Property | From → to | Duration, easing, delay |
|---|---|---|---|---|---|
| Scan loop (spectacle 1 of 1) | in view (35%) | photo, sweep, outlines, chip, findings card | see beats | | about 11s a loop, paused off screen |
| Scan sweep | while a scan runs (the loop's checking and clue beats; the app's checking step) | a band with a leading line: signature gradient in the app, ink on the landing | transform | translateY -100% → 360% (top to bottom of the photo) | 1900ms, `cubic-bezier(0.45, 0, 0.55, 1)`, loops until the verdict lands |
| Beat: checking | loop start | chip | content | dots, "Checking" | 700ms |
| Beat: each clue | every 800ms × 4 | outline; findings row | opacity, scale; opacity, y | 0, 1.06 → 1, 1; 0, 8px → 1, 0 | 360ms / 320ms, `--ease` |
| Beat: found | after 4 clues | chip | colour, letters | ink → your-block tint; letter roll | 200ms colour, 260ms per letter, 18ms apart; hold 2200ms |
| Beat: fixing | after found | photo; outlines; badges | background; dashed blue outlines in | slot → fixed slot | 420ms; 90ms stagger; hold 1400ms |
| Beat: far off | after fixing | chip | colour, letters | ink → far-off tint | hold 3000ms, then fade out 600ms |
| Verdict change in the app | band changes | chip | colour, letters | | 200ms, letter roll 260ms |
| Running step | while a step runs | typing dots | opacity steps | | 1.2s loop, only while work runs |

Round 3 additions:

| Moment | Trigger | Element | Property | From → to | Duration, easing |
|---|---|---|---|---|---|
| Hero mesh | always, on the landing | three hue layers and a soft cyan wash | transform | each drifts 10 to 14%, turns up to 18deg, scales up to 1.2 | 22s, 26s, 30s, 34s, ease-in-out, alternate |
| Scroll reveal | first time a block enters the view | section text, panels, privacy rows, closing | opacity, y | 0, 16px → 1, 0 | 700ms, `--ease`; panels 80ms after their text, privacy rows 80ms apart |
| Hover arrow | hover or focus on primary links and buttons | chevron; tail | x; opacity | 0 → 3px; 0 → 1 | 140ms, `--ease` |

Interaction feedback, not decoration, so it stays:

| Moment | Trigger | Element | Property | From → to | Duration, easing |
|---|---|---|---|---|---|
| Press | pointer down | buttons | scale | 1 → 0.98 | 140ms |
| Hover | pointer over | buttons, links, tiles | colour, background, shadow ring | | 140ms |
| Menu, sheet | open | overlay; dialog | opacity; opacity, y | 0 → 1; 0, 16px → 1, 0 | 200ms overlay, 300ms sheet (Vaul animates the phone drawer) |

The hero's entrance fade was removed in round 2 and stays out: the hero is in the first view, and reveals never hide what is already on screen.

## Rules kept

- One curve for everything but the sweep: `cubic-bezier(0.22, 1, 0.36, 1)`. The sweep uses an even in-out curve, `cubic-bezier(0.45, 0, 0.55, 1)`, so it reads as a steady pass rather than a flick.
- The signature gradient moves in one place per screen: the hero mesh on the landing, the sweep in the app.
- Only transform, opacity, colour and background animate; no layout properties.
- Named transitions (`transition-colors`, `transition-[transform,opacity]`), never `transition-all`.
- No pulse, ping, float, parallax or hover scale. Cards don't lift on hover unless they are clickable.
- `prefers-reduced-motion`: every animation stops, the mesh holds still, reveals hide nothing, the sweep is hidden, the letter roll shows the word at once, and the scan loop rests on its "found your block" frame.
