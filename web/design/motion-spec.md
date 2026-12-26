# Motion spec

Stage 3b. Signal's page moves very little: colour transitions of about 0.3s, no scroll reveals, no parallax, and one animated panel. This build keeps that restraint. On Dec 26 the landing went back to it (the owner: "unslop it"): the drifting sky, the scroll reveals, the lens and the phones are gone, and three things move by themselves: the line on the first screen, once; the row of photos; and the results' dots, once.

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
| Scan sweep | while a scan runs (the app's checking step) | a line with a faint trail, in the marks' colours | transform | translateY -100% → 360% (top to bottom of the photo) | 1900ms, `cubic-bezier(0.45, 0, 0.55, 1)`, loops until the verdict lands |
| Verdict change in the app | band changes | chip | colour, letters | | 200ms, letter roll 260ms |
| Running step | while a step runs | typing dots | opacity steps | | 1.2s loop, only while work runs |

The landing's first screen (Dec 26):

| Moment | Trigger | Element | Property | From → to | Duration, easing |
|---|---|---|---|---|---|
| Before and after | once, while 40% of the photo is on screen | a white line, and the fixed photo behind it | x; clip-path | the clues stand; right edge → left edge; the fixed photo stands; left edge → 54% | 2600ms; 1500ms, `--ease-sweep`; 2600ms; 1000ms, ease-out. Any press, pull or key on it ends that at once. Under reduced motion it stands at 54% |
| A clue's name | the line comes within 22px of it | the name | opacity | 1 → 0, and its counterpart 0 → 1 once the line is past | 160ms, `--ease` |
| Hover arrow | hover or focus on the hero's "Try this photo" | chevron; tail | x; opacity | 0 → 3px; 0 → 1 | 140ms, `--ease` |

Round 4, the owner's picks (Dec 20):

| Moment | Trigger | Element | Property | From → to | Duration, easing |
|---|---|---|---|---|---|
| Curved row | on the landing, while it is on screen | ten photo tiles round a cylinder, each cut into 16 strips | transform (one rotateY per tile) | right → left round the arc | one tile per 4s, linear, infinite; a tile takes its next photo while off screen. Under reduced motion every tile pauses where it stands, so the band is a finished still |
| Level pill | a level is picked, or the knob is dragged | the white knob; the label colours | translate, scale; colour | to the level's slot | springs, not a timed slide (round 5). Held: a stiff critically damped spring (ω 55) chasing the finger through detents, so the knob moves at 0.45× the finger's speed at a level and 1.55× between. Let go: ω 23, ζ 0.62, a slight overshoot, aimed 0.12s ahead of the release speed. Past an end: at most 2px of give and up to 10% narrower. Pressed: 0.96. Labels crossfade with the knob's position. Under reduced motion the knob jumps |

Round 9, the app's wait and its result. The photo and the headline stay where they are from step to step; only what changes moves.

| Moment | Trigger | Element | Property | From → to | Duration, easing |
|---|---|---|---|---|---|
| Clue found | the server names the clues | its close-up and name, over the empty frame that was there | opacity | 0 → 1 | 420ms, `--ease`, 50ms apart |
| Clue swapped | the server has swapped it | a tick in the second frame; the name makes room for "Swapped" | opacity, y | 0, 8px → 1, 0; name 10px → 0 | 420ms; 300ms |
| Clue swapped, in a sample | its fixing step | the clue's own box on the photo, and its second frame | clip-path | wipes in left to right | 560ms, `--ease`, 140ms apart |
| Step bar | a step runs | the running part | transform | fills with the clues swapped so far (300ms), or on its own to 88%, quick at first and then slower | up to 26s; 900ms in a sample |
| Change of steps | a step of the check begins | the old step, as a picture; the new words and buttons; a photo that was scrolled away | opacity; opacity, y; y | 1 → 0; 0, 10px → 1, 0; from where it was to under the header | 200ms; 420ms after 80ms; 500ms, `--ease`; none under reduced motion |
| Slider glide | 500ms after the answer, once | the divider, and the fixed side with it | x; clip | from the original whole (a sample: the fixed copy whole) to the middle, or beside it where it would cut a label or a number | 1100ms, ease-out. Taking hold of the slider stops it, a finger that scrolls past doesn't; under reduced motion it rests there at once |

Round 8 (Dec 21, the game played by the visitor since Dec 26), the game "You be the AI" and the headline's comma. Nothing in the game loops.

| Moment | Trigger | Element | Property | From → to | Duration, easing |
|---|---|---|---|---|---|
| Pin to comma | on load, once | the headline's comma | transform, opacity; then the path | drops from 1.2em above at 2.6×, lands, then its tail swings past the comma and settles | drop 400ms after 580ms, ease-in; bend 620ms, a damped spring. On phones the hole closes as it bends |
| The lens | a mouse over the photo | a round close-up of it, 2× | position | follows the pointer at once | fades in and out over 140ms; a finger gets none |
| The ring | distance to the nearest clue | the lens's edge | colour | white → highlighter yellow, from 17% of the photo's width away to 3% | follows the pointer |
| A tap | click, touch or Enter | a ring where it landed; a clue's outline and close-up | transform, opacity | the ring grows from 0.35 and fades; the outline closes in from 1.25; the close-up fades in | 520ms; 320ms; 320ms, `--ease` |
| The example | five seconds in view and nobody has played, once; never under reduced motion | the first clue | as a tap | | |
| The answer | a clue brings you closer | the giant word's letters | transform, opacity | the old letters sink, then the new ones come up, 42ms apart; "Right" stays while only the end changes | 220ms out; 620ms in, from 140ms |
| The swap, moving in | by itself, 2.4s after the door is found, then again for each of three stops | the photo in its frame | transform | in on the clues of this stop, up to 2.6×, and at the end back out | 800ms, `--ease-sweep`. Under reduced motion the photo stays where it is |
| The swap itself | 700ms later | a white line over the clue; the fixed copy behind it, there and in its close-up | left; clip-path | left to right; the word and the sky go a step back, and the outline fades | 620ms, `--ease-sweep`; the new clue stands until 1300ms are over |

The results' dots (Dec 23):

| Moment | Trigger | Element | Property | From → to | Duration, easing |
|---|---|---|---|---|---|
| The lights go out | 70% of a group's dots are in view, once | the dots of the photos the AI didn't find any more | opacity | lit → a ring | 500ms each, 60ms apart, from 400ms on. Under reduced motion, on paper and before the page has run they are out |

Interaction feedback, not decoration, so it stays:

| Moment | Trigger | Element | Property | From → to | Duration, easing |
|---|---|---|---|---|---|
| Press | pointer down | buttons | scale | 1 → 0.97 | 140ms |
| Hover | pointer over | buttons, links, tiles | colour, background, shadow ring | | 140ms |
| Menu, sheet | open | overlay; dialog | opacity; opacity, y | 0 → 1; 0, 16px → 1, 0 | 200ms overlay, 300ms sheet (Vaul animates the phone drawer) |
| A page that isn't there yet | 400ms after the press on its link | the sign "Opening…", where the messages stand | opacity | 0 → 1 | 200ms |

The words of the first screen rise in once, when the site is opened, and not on the way back to it. Nothing else on the landing hides before it is seen.

## Rules kept

- One curve for everything but the sweep: `cubic-bezier(0.22, 1, 0.36, 1)`. The sweep uses an even in-out curve, `cubic-bezier(0.45, 0, 0.55, 1)`, so it reads as a steady pass rather than a flick.
- Only transform, opacity, colour, background, clip-path (the wipes) and one SVG path (the comma) animate; the lines on the first screen and in the game move with `left`, in step with their clips. No other layout properties, and nothing is tied to the scroll. Nothing is ever blurred in or out: in this product a blur means a hidden thing.
- Named transitions (`transition-colors`, `transition-[transform,opacity]`), never `transition-all`.
- No pulse, ping, float, parallax or hover scale. Signs never spin, flip or fly out of a photo (the owner, Dec 21). Cards don't lift on hover unless they are clickable.
- `prefers-reduced-motion`: every animation stops, the first screen's line stands between the clues, the comma is simply there, in the game the photo stays where it is and the made-up clues appear at once, the results' dots are out, the sweep is hidden, the letter roll shows the word at once, the compare slider doesn't glide, the row is a still band, and the level pill's knob jumps.
