# Design brief

Stage 2, uxui-workflow phases 2 and 3.

## Direction (unslop's five lines)

- **Product:** a phone web app that checks a photo the way a stalker's AI would, fixes what gives your place away without blurring, then checks again.
- **Character:** calm, plain-spoken, on your side. A privacy tool, not an alarm.
- **World:** the street outside your door seen through a phone camera, and the paper map around it: house numbers, street signs, porches.
- **Moments:** the scan that turns into a verdict chip, after Signal's typing bubble that turns into a locked chip; the compare slider where the fix is hard to spot.
- **Signature:** the plain answer (your block, your town, far off) on a flat tinted label flush in the photo's corner (the owner's pick, Dec 20, after the pill with a status dot read as AI-made). It names a band, never a point. The three-rings icon was retired on Dec 20, when the owner called it AI-looking. Since round 4 the logo is the Comma, a map pin bent into a comma (the owner's pick).

## Signal's system, translated

| signal.org | Before You Post |
|---|---|
| Periwinkle hero block, phones on the right hanging past the edge | Pale blue hero block, a before phone and an after phone hanging past the edge |
| Text in a third, rounded pastel panel in two thirds, alternating | Same grid; panels in pale blue, violet and cyan |
| One blue accent | One blue accent, `#3A5BFF`, for buttons and links only |
| Inter at 800, Title Case | Inter at 600, sentence case, same sizes and tight leading |
| Encryption animation: dots, locked chip, letters decrypt | Scan loop: the signature gradient sweeps the photo, clues are outlined one by one, the chip rolls into the band, the clues are swapped, the chip rolls to far off |
| Dark footer | Navy footer |

## Owner's palette (Dec 20)

The first round offered three hero directions (A colour block, B street sign, C night porch) at `#/directions`. The owner then approved a new palette and style, which replaces all three, so the directions page is gone and B's green is retired.

| Role | Value |
|---|---|
| Ink, paper, card | `#0A2540`, `#F6F9FC`, `#FFFFFF` |
| Raised, sunken | `#EDF1F7`, `#E2E8F0` |
| Text: primary, secondary, muted | `#0A2540`, `#425466`, `#5A6B7E` |
| Accent, hover, tint | `#3A5BFF` (buttons and links only), `#2A47E0`, `#E8EEFF` |
| Signature gradient | `#3A5BFF` → `#7A5CFF` → `#00C2FF`, retired on Dec 22: it was last used by the app's scan sweep. The landing opens and closes on a dusk sky with grain (round 6, see `DESIGN.md`), and two grain bands run navy to blue (round 5) |
| Panels | round 4: card, raised and pale blue `#DCE4FF`, each with a hairline (violet and cyan retired) |
| Verdict chips | round 7, solid from the dusk: far off `#3D50AA` / white, your town `#F08A52` / ink, your block `#B3261E` / white (the pale tints before it: `#E8EEFF`, `#FBF1DD`, `#FBE7E4`). No traffic-light green, never "safe" |
| Footer | the closing on the hero's dusk turned over, darkening to navy `#0A2540` (round 6) |
| Dark mode | navy based: page `#0A2540`, card `#0F2D4F`, text `#F6F9FC`; the page opens light, with a Light and Dark switch in the footer (no System option) |
| Type | Inter Variable. Desktop 14 / 16 / 20 / 40 / 60; phones 14 / 16 / 18 / 32 / 40. App titles 24 on phones, 40 on desktop. Weight 600 for headings, sentence case |
| Radius | 12 to 16 for cards, panels and photos; 8 for controls |
| Borders and shadows | 1px hairlines; soft navy shadows on raised cards and dialogs |
| Spacing | 4px scale; landing sections 96 to 128 apart |
| Motion | the scan and the verdict, plus (round 3) the hero mesh drift, scroll reveals and hover arrows. One curve `cubic-bezier(0.22, 1, 0.36, 1)`; the sweep and drift use in-out |

## Round 3: the Stripe feel (Dec 20)

The owner saw the round 2 preview in their app's dark mode, a flat navy block with one phone, and said it didn't have the Stripe feel. stripe.com is blocked in this build's network, so this round works from Stripe's well-known patterns rather than fresh captures:

| Stripe pattern | Here |
|---|---|
| Animated gradient behind the hero, cut by an angled edge | The signature gradient as a slow mesh in a band behind the nav and hero, bottom edge at 6 degrees (Stripe cuts steeper; 6 keeps Signal's calm) |
| Product UI as layered cards with long soft shadows | Found card, fixed card and a hidden-data card at real size, `--shadow-deep`, overlapping only empty areas |
| Tight display type, clear scale | 72 at -0.04em from 1280; five sizes per width |
| Small eyebrow labels | A pill over the hero headline; short labels over each section |
| Dark navy section further down | The privacy section as a navy band, both edges at the hero's angle |
| Hover arrows, crisp 1px borders | Chevron with a tail on primary links; hairlines on cards, panels, chips and slider tags |

What stays from Signal: the alternating third and two-thirds sections, pale flat panels, plain words, and a light page.

Why the gradient left the landing's scan loop: the brief allows it once, and the hero now holds it. In the app, which has no hero, the scan sweep kept it until Dec 22.

## Round 4: real visuals, less slop (Dec 20)

The owner flagged the hero's "Privacy check for photos" pill as AI slop, didn't like the floating card stack beside the headline, and asked for real visuals that would catch a judge's eye, plus a rounded frosted-glass top bar. The reviewer's round 2 notes asked for the same cuts.

| Round 3 | Round 4 |
|---|---|
| Pill over the hero headline, eyebrow over every section | Gone. Headings stand alone |
| Three floating product cards with grey photo slots | One real photo card at real size, the product's loop playing on it |
| Soft gradient mesh with feathered blobs | One crisp-edged diagonal band behind the photo, 6 degree lower edge, the gradient drifting inside it |
| See-through nav strip | A floating frosted-glass bar, rounded, inset from the edges: the page's one glass element |
| Chevrons on buttons | One, on the hero's text link |
| Every section repeating the before and after | Each panel shows only its own step: the scan, the stand-ins (detail crops), the second check on the fixed pass, the swapped screenshot |
| Panels in blue, violet and cyan | Card, raised and one pale blue tint |
| Grey photo slots | AI-made sample photos with made-up places and people, and a ride screenshot drawn in code |
| Target-rings logo | The Comma logo set; the band icon became a status dot, then went entirely (Dec 20) |

Unsplash was tried for photos, but its site turns away automated visitors, so the samples are made for this project instead: every clue in them (house number, street sign, boarding pass text) is fictional, and the fixed versions keep the framing so only the clue pixels change.

After the reviewer passed round 4, one build swapped the band for a rounded gradient frame around the photo. The owner preferred the diagonal spike, so it is back; the nav's glass is now mostly opaque, so the band only tints it. The owner also found the proof dial empty, so "Checked again after the fix" now shows the fixed boarding pass with its before and after answers.
