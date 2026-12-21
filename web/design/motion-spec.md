# Motion spec

Stage 3b. Signal's page moves very little: colour transitions of about 0.3s, no scroll reveals, no parallax, and one animated panel. This build keeps that restraint. Round 2 limited motion to the scan and the verdict; round 3, asked to feel more like Stripe, added the hero's gradient drift, scroll reveals and hover arrows. Round 4 puts the product loop on the hero photo, keeps the drift inside a crisp-edged band and keeps one hover arrow.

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
| Scroll reveal | first time a block enters the view | section text, panels, privacy rows, closing | opacity, y | 0, 16px → 1, 0 | 700ms, `--ease`; panels 80ms after their text, privacy rows 80ms apart |

Round 4 (the round 3 mesh and the hover arrows on buttons are gone):

| Moment | Trigger | Element | Property | From → to | Duration, easing |
|---|---|---|---|---|---|
| Hero sky drift | always, on the landing | the dusk sky inside the hero; its clip-path edge stays put | transform | translate (-6%, 2%) → (6%, -2%) | 22s, `--ease-sweep`, alternate |
| Hero loop | in view (30%) | the porch photo, its marks and chip | see beats | | found 2600 · fixing 1900 · far off 3200 · reset 700 · checking 700 · both signs 550, the number 650: about 10s, paused off screen |
| Beat: found | loop start | clue boxes with name tags; chip | opacity | 0 → 1 | 240ms; chip rolls to "Your block" |
| Beat: fixing | after found | the two street signs and the house number, as pieces over the photo | transform (translate3d, rotateY and rotateX) in the photo's own perspective; drop-shadow | out toward the viewer, half a turn, back into place | 1700ms: out by 30%, turning from 20% to 76%, back from 62%; the number 180ms after the signs. The outlines fade in 150ms as they lift. The fixed photo takes over once they land |
| Beat: reset, checking | after far off | fixed photo; chip | opacity; letters | fades out (it stays uncovered while it fades); dots, "Checking" | 600ms, `--ease` |
| Scan loop (pass photo) | in view (35%) | highlighter strokes (round 5, replacing numbered boxes), list rows, chip | stroke-dashoffset of a mask; opacity | one clue every 650ms × 5, each stroke drawn left to right in 420ms (`--ease`; the route's second line 180ms after its first), hold 3000 on "Your town", fade 600 | about 8s a loop |
| Hover arrow | hover or focus on the hero's "Try this photo" | chevron; tail | x; opacity | 0 → 3px; 0 → 1 | 140ms, `--ease` |

Round 4, the owner's picks (Dec 20):

| Moment | Trigger | Element | Property | From → to | Duration, easing |
|---|---|---|---|---|---|
| Curved row | always, on the landing | ten photo tiles round a cylinder, each cut into 16 strips | transform (one rotateY per tile) | right → left round the arc | one tile per 4s, linear, infinite; a tile takes its next photo while off screen. Under reduced motion every tile pauses where it stands, so the band is a finished still |
| Level pill | a level is picked, or the knob is dragged | the white knob; the label colours | translate, scale; colour | to the level's slot | springs, not a timed slide (round 5). Held: a stiff critically damped spring (ω 55) chasing the finger through detents, so the knob moves at 0.45× the finger's speed at a level and 1.55× between. Let go: ω 23, ζ 0.62, a slight overshoot, aimed 0.12s ahead of the release speed. Past an end: at most 2px of give and up to 10% narrower. Pressed: 0.96. Labels crossfade with the knob's position. Under reduced motion the knob jumps |

Round 6, the owner's picks (Dec 20). The second check's wipe, sweep and letter roll are gone with the panel they played in: the section is now a before-and-after slider of the pass between its two answers.

| Moment | Trigger | Element | Property | From → to | Duration, easing |
|---|---|---|---|---|---|
| Slider lean | 500ms after a compare slider is 60% in view, once: the landing's second check, the app's result | the divider, and the fixed side with it | x; clip | leans 14% to the right and back | 1100ms, out and back on a sine with a soft start. Any touch of the slider stops it; under reduced motion it stays put |

Round 8 (Dec 21), the landing's playable parts. Nothing here loops: each plays once by itself when it comes into view, then moves only when somebody moves it.

| Moment | Trigger | Element | Property | From → to | Duration, easing |
|---|---|---|---|---|---|
| Pin to comma | on load, once | the headline's comma | transform, opacity; then the path | drops from 1.2em above at 2.6×, lands, then its tail swings past the comma and settles | drop 400ms after 580ms, ease-in; bend 620ms, a damped spring. On phones the hole closes as it bends |
| The light | pointer; "Show me"; once by itself 900ms after the section is 55% in view | the round light, its soft pool | transform | eases toward the pointer (0.26 of the way a frame), or to the next clue (0.055) | runs only while it moves |
| The sky | distance to the nearest clue: warm under 200px of the photo, hot under 60 | two warmer skies over the cold one | opacity | 0 ↔ 1 | 800ms, `--ease` |
| The word | the sky changes | its letters | transform, opacity | up from behind the rooftops, 42ms apart; the old word sinks | 620ms in, 260ms out |
| Porch light | the last clue is found | the lit porch | opacity | 0 → 1 | 700ms, `--ease` |
| Swap | "Swap them" | the signs, the number | rotateY, rotateX | half a turn to the stand-ins | 1300ms |
| Signpost | a mouse brushing past, a flick, a click, "Spin the signs"; once by itself at 45% in view | each sign about the pole | rotateY; the light on each face follows the angle | keeps the push, slows, and settles on the nearest face like a weathervane | friction 1.15/s, then a spring (k 58, c 5.4) under 420°/s. The name changes while the sign is edge-on |

Interaction feedback, not decoration, so it stays:

| Moment | Trigger | Element | Property | From → to | Duration, easing |
|---|---|---|---|---|---|
| Press | pointer down | buttons | scale | 1 → 0.98 | 140ms |
| Hover | pointer over | buttons, links, tiles | colour, background, shadow ring | | 140ms |
| Menu, sheet | open | overlay; dialog | opacity; opacity, y | 0 → 1; 0, 16px → 1, 0 | 200ms overlay, 300ms sheet (Vaul animates the phone drawer) |

The hero's entrance fade was removed in round 2 and stays out: the hero is in the first view, and reveals never hide what is already on screen.

## Rules kept

- One curve for everything but the sweep: `cubic-bezier(0.22, 1, 0.36, 1)`. The sweep uses an even in-out curve, `cubic-bezier(0.45, 0, 0.55, 1)`, so it reads as a steady pass rather than a flick.
- One gradient moves per screen: the dusk sky drifts inside the hero on the landing (its grain stays still), and the signature gradient is the sweep in the app. The grain bands and the closing's dusk are still.
- Only transform, opacity, colour, background, drop-shadow (the hero's pieces while they are out) and one SVG path (the comma) animate; no layout properties. Nothing is tied to the scroll between the hero and the row: they are two plain sections (the owner, Dec 20).
- Named transitions (`transition-colors`, `transition-[transform,opacity]`), never `transition-all`.
- No pulse, ping, float, parallax or hover scale. Cards don't lift on hover unless they are clickable.
- `prefers-reduced-motion`: every animation stops, the gradient holds still, the hero rests on its far-off frame, the comma is simply there, the light jumps to each clue, the signs show the next name without turning, reveals hide nothing, the sweep is hidden, the letter roll shows the word at once, the scan loop rests on its found frame, the compare sliders don't lean, the row is a still band, and the level pill's knob jumps.
