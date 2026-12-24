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
| Scan sweep | while a scan runs (the app's checking step) | a line with a faint trail, in the marks' colours | transform | translateY -100% → 360% (top to bottom of the photo) | 1900ms, `cubic-bezier(0.45, 0, 0.55, 1)`, loops until the verdict lands |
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
| Hero sky drift | on the landing, while it is on screen | the dusk sky inside the hero; its clip-path edge stays put | transform | translate (-6%, 2%) → (6%, -2%) | 22s, `--ease-sweep`, alternate |
| Hero loop | in view (30%) | the porch photo, its marks and chip | see beats | | found 2600 · fixing 1500 · far off 3400 · reset 700 · checking 700 · three clues 550, 550, 650: about 11s, paused off screen |
| Beat: found | loop start | clue boxes with name tags; chip | opacity | 0 → 1 | 240ms; chip rolls to "Your town", under "How close an AI gets" |
| Beat: fixing | after found | the fixed photo; a white divider | clip-path; x | wipes in left to right | 1400ms, `--ease-sweep`; "Swapped" tags on the changed boxes |
| Beat: reset, checking | after far off | fixed photo; chip | opacity; letters | fades out (it stays uncovered while it fades); dots, "Checking" | 600ms, `--ease` |
| Hover arrow | hover or focus on the hero's "Try this photo" | chevron; tail | x; opacity | 0 → 3px; 0 → 1 | 140ms, `--ease` |

Round 4, the owner's picks (Dec 20):

| Moment | Trigger | Element | Property | From → to | Duration, easing |
|---|---|---|---|---|---|
| Curved row | on the landing, while it is on screen | ten photo tiles round a cylinder, each cut into 16 strips | transform (one rotateY per tile) | right → left round the arc | one tile per 4s, linear, infinite; a tile takes its next photo while off screen. Under reduced motion every tile pauses where it stands, so the band is a finished still |
| Level pill | a level is picked, or the knob is dragged | the white knob; the label colours | translate, scale; colour | to the level's slot | springs, not a timed slide (round 5). Held: a stiff critically damped spring (ω 55) chasing the finger through detents, so the knob moves at 0.45× the finger's speed at a level and 1.55× between. Let go: ω 23, ζ 0.62, a slight overshoot, aimed 0.12s ahead of the release speed. Past an end: at most 2px of give and up to 10% narrower. Pressed: 0.96. Labels crossfade with the knob's position. Under reduced motion the knob jumps |

Round 6, the owner's picks (Dec 20). The second check's wipe, sweep and letter roll are gone with the panel they played in: the section is now a before-and-after slider of the pass between its two answers.

| Moment | Trigger | Element | Property | From → to | Duration, easing |
|---|---|---|---|---|---|
| Both checks on the boarding pass (Dec 22) | half in view, once | highlighter strokes and the clues' names; the label; then the divider, and the fixed side with it | stroke-dashoffset of a mask, opacity; x and clip | one clue every 420ms × 6, each stroke drawn left to right in 420ms (the route's second line 180ms after its first), "Your town" stands for 1.4s, then the divider glides from the right edge to just left of the new name | about 5.3s in all; the glide 1100ms, ease-out. Taking hold of the slider ends it at once, a finger that scrolls past doesn't; under reduced motion it opens on the last frame |

Round 9, the app's wait and its result. The photo and the headline stay where they are from step to step; only what changes moves.

| Moment | Trigger | Element | Property | From → to | Duration, easing |
|---|---|---|---|---|---|
| Clue found | the server names the clues | its close-up and name, over the empty frame that was there | opacity | 0 → 1 | 420ms, `--ease`, 50ms apart |
| Clue swapped | the server has swapped it | a tick in the second frame; the name makes room for "Swapped" | opacity, y | 0, 8px → 1, 0; name 10px → 0 | 420ms; 300ms |
| Clue swapped, in a sample | its fixing step | the clue's own box on the photo, and its second frame | clip-path | wipes in left to right | 560ms, `--ease`, 140ms apart |
| Step bar | a step runs | the running part | transform | fills with the clues swapped so far (300ms), or on its own to 88%, quick at first and then slower | up to 26s; 900ms in a sample |
| Change of steps | a step of the check begins | the old step, as a picture; the new words and buttons; a photo that was scrolled away | opacity; opacity, y; y | 1 → 0; 0, 10px → 1, 0; from where it was to under the header | 200ms; 420ms after 80ms; 500ms, `--ease`; none under reduced motion |
| Slider glide | 500ms after the answer, once | the divider, and the fixed side with it | x; clip | from the original whole (a sample: the fixed copy whole) to the middle, or beside it where it would cut a label or a number | 1100ms, ease-out. Taking hold of the slider stops it, a finger that scrolls past doesn't; under reduced motion it rests there at once |

Round 8 (Dec 21), the game "You be the AI" and the headline's comma. The game plays once, by itself or in someone's hand, only while it fills half the window; nothing in it loops. How the light moves is in `lib/light.ts` (Dec 23).

| Moment | Trigger | Element | Property | From → to | Duration, easing |
|---|---|---|---|---|---|
| Pin to comma | on load, once | the headline's comma | transform, opacity; then the path | drops from 1.2em above at 2.6×, lands, then its tail swings past the comma and settles | drop 400ms after 580ms, ease-in; bend 620ms, a damped spring. On phones the hole closes as it bends |
| The light | pointer; "Show me"; by itself 900ms after the section comes into view, then 3.4s after each find, while nobody has it | the round light, its soft pool | translate, transform | in a hand it moves with it at once, and only the way from where it was picked up closes (to a third every 55ms); by itself it eases to the next clue (to a third every 295ms) | runs only while it moves |
| The light at the words | in a mouse's hand its edge would touch them, or is clear of them by 12px | the same | opacity, scale | it goes out where it is: 1 ↔ 0, 1 ↔ 0.75, the arrow in its place, and comes back at the mouse | 140ms, `--ease` |
| The ring | distance to the nearest clue | the light's edge | colour | white → highlighter yellow, from 230 to 60 of the photo's pixels away | follows the light |
| The guess | a clue is found (the middle of the light within 18 of the photo's pixels of it for 150ms) | the giant word's letters | transform, opacity | the old letters sink, then the new ones come up from behind the rooftops, 42ms apart; "Your" stays while only the end changes | 220ms out; 620ms in, from 140ms |
| The sky | the same | two warmer skies over the cold one | opacity | 0 ↔ 1 | 800ms, `--ease` |
| Porch light | the last clue is found | the lit porch | opacity | 0 → 1 | 700ms, `--ease` |
| The fix | by itself, 2.4s after the last clue | one white line; the ember sky and the porch light go, the stand-ins come, in the street and inside the light | one length, `--fix-x`, that places the line and every clip-path, so they can't drift apart | left to right | 1400ms, `--ease-sweep` |

Interaction feedback, not decoration, so it stays:

| Moment | Trigger | Element | Property | From → to | Duration, easing |
|---|---|---|---|---|---|
| Press | pointer down | buttons | scale | 1 → 0.97 | 140ms |
| Hover | pointer over | buttons, links, tiles | colour, background, shadow ring | | 140ms |
| Menu, sheet | open | overlay; dialog | opacity; opacity, y | 0 → 1; 0, 16px → 1, 0 | 200ms overlay, 300ms sheet (Vaul animates the phone drawer) |
| A page that isn't there yet | 400ms after the press on its link | the sign "Opening…", where the messages stand | opacity | 0 → 1 | 200ms |

The hero's entrance fade was removed in round 2 and stays out: the hero is in the first view, and reveals never hide what is already on screen.

## Rules kept

- One curve for everything but the sweep: `cubic-bezier(0.22, 1, 0.36, 1)`. The sweep uses an even in-out curve, `cubic-bezier(0.45, 0, 0.55, 1)`, so it reads as a steady pass rather than a flick.
- One gradient moves per screen: the dusk sky drifts inside the hero on the landing (its grain stays still). The grain bands and the closing's dusk are still.
- Only transform, opacity, colour, background, clip-path (the wipes) and one SVG path (the comma) animate; the game's 2px line moves with `left`, in step with its clips. No other layout properties. Nothing is tied to the scroll between the hero and the row: they are two plain sections (the owner, Dec 20).
- Named transitions (`transition-colors`, `transition-[transform,opacity]`), never `transition-all`.
- No pulse, ping, float, parallax or hover scale. Signs never spin, flip or fly out of a photo (the owner, Dec 21). Cards don't lift on hover unless they are clickable.
- `prefers-reduced-motion`: every animation stops, the gradient holds still, the hero rests on its far-off frame, the comma is simply there, the light waits for "Show me" and jumps to each clue, the stand-ins appear at once, reveals hide nothing, the sweep is hidden, the letter roll shows the word at once, the compare sliders don't glide, the row is a still band, and the level pill's knob jumps.
