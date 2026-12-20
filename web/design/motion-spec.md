# Motion spec

Stage 3b. Signal's page moves very little: colour transitions of about 0.3s, no scroll reveals, no parallax, and one animated panel. This build keeps that restraint.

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
| Scan loop (spectacle 1 of 1) | in view (35%) | photo, outlines, chip, findings card | see beats | | about 11s a loop, paused off screen |
| Beat: checking | loop start | chip | content | dots, "Checking" | 700ms |
| Beat: each clue | every 800ms × 4 | outline; findings row | opacity, scale; opacity, y | 0, 1.06 → 1, 1; 0, 8px → 1, 0 | 360ms / 320ms, `--ease` |
| Beat: found | after 4 clues | chip | colour, letters | ink → block red; letter roll | 200ms colour, 260ms per letter, 18ms apart; hold 2200ms |
| Beat: fixing | after found | photo; outlines; badges | background; dashed green outlines in | slot → fixed slot | 420ms; 90ms stagger; hold 1400ms |
| Beat: far off | after fixing | chip | colour, letters | ink → far green | hold 3000ms, then fade out 600ms |
| Hero entrance | page load | hero text | opacity, y | 0, 8px → 1, 0 | 420ms, once |
| Press | pointer down | buttons | scale | 1 → 0.98 | 140ms |
| Hover | pointer over | buttons, links, tiles | colour, background, shadow ring | | 140ms |
| Verdict change in the app | band changes | chip | colour, letters | | 200ms, letter roll 260ms |
| Running step | while a step runs | typing dots | opacity steps | | 1.2s loop, only while work runs |
| Menu, sheet | open | overlay; dialog | opacity; opacity, y | 0 → 1; 0, 16px → 1, 0 | 200ms overlay, 300ms sheet (Vaul animates the phone drawer) |

## Rules kept

- One curve everywhere: `cubic-bezier(0.22, 1, 0.36, 1)`.
- Only transform, opacity, colour and background animate; no layout properties.
- Named transitions (`transition-colors`, `transition-[transform,opacity]`), never `transition-all`.
- No pulse, ping, float, parallax or hover scale.
- `prefers-reduced-motion`: every animation stops, the letter roll shows the word at once, and the scan loop rests on its "found your block" frame.
