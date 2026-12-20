# Design brief

Stage 2, uxui-workflow phases 2 and 3.

## Direction (unslop's five lines)

- **Product:** a phone web app that checks a photo the way a stalker's AI would, fixes what gives your place away without blurring, then checks again.
- **Character:** calm, plain-spoken, on your side. A privacy tool, not an alarm.
- **World:** the street outside your door seen through a phone camera, and the paper map around it: house numbers, street signs, porches, map tones.
- **Moments:** the scan that turns into a verdict chip, after Signal's typing bubble that turns into a locked chip; the compare slider where the fix is hard to spot.
- **Signature:** three rings around you (your block, your town, far off). It is the logo mark, the icon in the verdict chip and the proof dial, and nowhere else. It names a band, never a point.

## Signal's system, translated

| signal.org | Before You Post |
|---|---|
| Periwinkle hero block, phones on the right hanging past the edge | Sky hero block, a before phone and an after phone hanging past the edge |
| Text in a third, rounded pastel panel in two thirds, alternating | Same grid; panels in map tones: sand, sage, sky, dusk |
| One blue accent | One street-sign green accent (direction B) |
| Inter at 800, Title Case | Inter at 600, sentence case, same sizes and tight leading |
| Encryption animation: dots, locked chip, letters decrypt | Scan loop: clues outlined one by one, the chip rolls into the band, the clues are swapped, the chip rolls to far off |
| Dark footer | Dark green-black footer |

## Rule of three: hero directions (`#/directions`)

Same copy, content priority and action. They differ in colour, device pose and mood.

| | A · Colour block | B · Street sign (recommended) | C · Night porch |
|---|---|---|---|
| Block | periwinkle `#a9c1f5` | sky `#bfd4f2` | ink `#172033` |
| Accent | cobalt `#2c5bd8` | street-sign green `#0b6b4c` | porch-light amber `#9a5b00` |
| Phones | tilted, overlapping, like Signal | upright, side by side, staggered | upright, staggered |
| Reads as | closest to Signal | Signal's system in our own colours | most dramatic, least like Signal |

Why B: it keeps everything that makes Signal's page work while looking like its own product, its green comes from the world (street signs) instead of from Signal, and the "far off" band can share the accent, so the good outcome and the primary action read as one path. The red, amber and green band colours are semantic, used only for verdicts. The owner picks; A and C stay one prop away (`<Hero direction="A" />`).

## Tokens (B)

| Role | Value |
|---|---|
| Page, card, raised, sunken | `#fdfcf9`, `#ffffff`, `#f6f5f0`, `#ecebe4` |
| Empty photo slot, fixed slot | `#e4e2d9`, `#dfe3dc` |
| Text: primary, secondary, muted | `#1a1b17`, `#4a4c44`, `#6b6d64` (5.1:1 on the page) |
| Accent, hover, tint | `#0b6b4c` (6.5:1 with white), `#08573f`, `#dceee4` |
| Panels | sky `#bfd4f2`, sage `#c5dfcb`, sand `#eddfc6`, dusk `#d9d3e8` |
| Bands | block `#b3361f`, town `#8c5300`, far `#0b6b4c`, each with a tint |
| Footer | `#18241f` |
| Type | Inter Variable. Desktop 14 / 16 / 20 / 40 / 60; phones 14 / 16 / 18 / 32 / 40. App titles 24 on phones, 40 on desktop. Weights 400, 500, 600 |
| Radius | controls 8, cards 12 to 16, panels 20, phone screen 48 |
| Spacing | 4px scale; landing sections 96 to 128 apart |
| Motion | one curve `cubic-bezier(0.22, 1, 0.36, 1)`; 140ms press, 200ms menus, 420ms entrances |
