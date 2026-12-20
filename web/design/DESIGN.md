# Before You Post · design system

The working rules for anyone adding screens. Values live in `src/styles/globals.css`; this page says how to use them. The palette and style are the owner's pick (Dec 20), described in `design-brief.md`.

## Product rules the UI must keep

- Show bands in words only, as a plain status: your block, your town, far off, or couldn't check. Never the AI's guess, a distance, a map pin or the AI's own words. Never call a photo "safe". A check that didn't finish never reads as a pass.
- Fixes swap or fill; nothing is ever blurred or blacked out.
- Consent before any photo leaves the phone, saying plainly that it goes to our server, with 18+ confirmation.
- Credit OpenStreetMap wherever map data is used.

## Colour

- Ink `#0A2540` for text and dark surfaces, paper `#F6F9FC` for the page, white cards. A cool neutral ramp between them: page, card, raised, sunken; text in three roles (primary, secondary, muted).
- One accent, blue `#3A5BFF`, for buttons and links only. It covers a few percent of a screen.
- One gradient per screen, never on text, buttons or panels. The landing opens and closes on dusk (the owner's pick, Dec 20, warmed toward orange at their ask): navy `#0A2540`, `#1F3478` and indigo `#3D50AA`, then rose `#B0708E`, orange `#F08A52`, amber `#FBB263` and a glow `#FFC879` at the horizon, with light film grain (`--dusk-*`); it echoes the porch photo, shot at dusk. In the hero the sky fills the top of the page with the horizon along its lower edge; the closing turns it over, the glow at its top edge darkening to navy, so the page ends where it began. The colour bands lie parallel to the 6 degree edges (174 degrees), so the horizon runs along the whole edge. Words on a gradient are white or pale blue `#C9D6FF` and sit only on its blue part: in the hero the warm part starts below the links, and the lines measure at least 5.2:1 with the grain counted. "Swapped, not blurred" sits on a full-width grain band of its own, mid-page, so no two gradients share a screen. The app's desktop start has the grain band too: navy to `#2A46D8` to `#3A5BFF` at 160 degrees with stronger grain, from the top of the page to a 6 degree edge that passes behind the drop card; the header and the heading sit on it in light words. The owner picked both from four flat, print-like options over the soft purple glow (Dec 20). Grain is a tiled picture of black and white specks blended soft-light (`.grain`), never a canvas. The signature gradient (`#3A5BFF` to `#7A5CFF` to `#00C2FF`) is left only for the app's scan sweep; the landing's scan loop sweeps in ink.
- Verdicts are flat solid labels, never traffic lights. On a photo the label sits flush in a corner, like a label on a print: its outer corner follows the photo's radius, the inner one is softer, and there is no pill, dot or shadow (the owner called the floating pill with its dot "so ai" and picked this from three, Dec 20). Off a photo it is a plain rounded label. The colours come from the dusk sky and warm up as the guess lands closer (the owner's pick of three sets, Dec 20, over the earlier pale tints): far off, indigo `#3D50AA` with white words; your town, sunset orange `#F08A52` with ink words; your block, ember red `#B3261E` with white words. Each reads at 6:1 or more, and they are the same in both themes. Couldn't check is a plain card with ink words, and a running check or fix is ink with light words. No green in the interface.
- Clue marks: on light surfaces (screenshots, empty slots) ink badges with a white halo; on photos white boxes and badges with a navy halo, and their name tags are white with ink text. Changed areas are dashed: deep blue `#2A3F9E` on light, pale blue `#C9D4FF` on photos.
- The landing's "Every clue, found" uses a highlighter instead (the owner called the boxed version sloppy, Dec 20): a yellow stroke (`--highlight`, `#FFE35B`, multiplied into the photo) drawn along each line it marks, in reading order. No boxes, badges or tags there. The list beside it is plain text with a small yellow swatch per clue, and a hairline ring for what hides in the file rather than in the picture. The verdict chip sits top left there, above the pass, so the cream "Your town" chip is never read as one of the yellow marks.
- Landing panels use the neutral ramp (card, raised) plus one tint, pale blue, each with a 1px hairline. Neighbouring panels never repeat a fill.
- The level pill's track is `--pill-track` (`#E6EBF2`, `#0A1A2F` in dark) with a card-white knob; unpicked names are muted ink, 4.57:1 on the track.
- The landing's dark moments are the hero's sky, the grain band and the closing. Privacy and the limits sit on paper, under hairlines (the owner's pick of the closing sections, Dec 20, replacing the navy privacy band). Every slanted edge is cut at 6 degrees.
- No glows, coloured shadows or blobs. One glass element, the floating nav bar (the owner's ask): a clear tint (`--glass`: 56% white, 64% navy in dark mode) over a strong blur that lifts the colours behind it (saturate 180%), a hairline (`--glass-edge`) and a soft shadow (`--shadow-glass`). The owner asked for it clear, not opaque (Dec 20, replacing the earlier 88%). At 56% the darkest thing that can pass behind it still leaves the nav's text at 4.6:1. Over the hero's sky, the grain band and the closing the bar takes the dark scheme (navy glass, light text) so it never turns into a grey slab (reviewer, Dec 20); at a slanted edge it switches where the edge crosses the middle of the bar. Nothing else is see-through.

## Dark mode

- Navy based: page `#0A2540`, cards `#0F2D4F`, text `#F6F9FC`. The verdict labels keep their colours. The nav's glass turns navy.
- Dark turns the dusk into night: the hero's sky and the closing's keep their shape but go deep, `#030C18` at the top through `#0E2352`, `#1F2D6B` and plum `#4E2F5E` to an ember horizon (`#9A4A3A`, `#C4683E`, `#E08A4E`). The tokens change on the page's dark theme only, never inside a `.scheme-night` island. The theme switch sits on the closing's sky, so the night is what its circle opens over; with one sky for both themes the switch looked broken (the owner, Dec 20).
- The page opens light, whatever the device says. The footer has a Light and Dark switch, with no System option (the owner's ask); the choice is saved on the device (`byp-theme`) and set as `data-theme` on `<html>`.
- The footer ends on the name, set as wide as the page in Inter 600 at -0.045em, white at 20% fading to nothing into the navy. It is a picture of the name, not a lockup (no Comma), so the logo's lockup rules don't apply to it. The footer no longer repeats the name in small type above its credits.
- The hero's words, the grain bands and the closing use the same dark tokens inside a light page (`.scheme-night`).
- Every token has a dark value in the same file. Use tokens, never raw colours, so new screens get dark mode for free.

## Type

- Inter Variable, weights 400, 500 and 600 (600 for headings only). Sentence case. No italics, no uppercase labels, no eyebrow labels over headings.
- Landing, from 1280: 72 (hero), 40 (sections), 20 (lead), 16 (body), 14 (small). 768 to 1279: the hero is 60. Phones: 40, 32, 18, 16, 14. Five sizes per screen width; the only extras are the digit in a clue badge (11px) and the verdict label's two sizes (15px on the landing's photos, 13px in the app). Text inside a drawn screenshot is the screenshot's own, at its own scale.
- The hero headline is tight: -0.04em at 72, -0.035em at 60.
- App: 24 headlines on phones, 40 on desktop; 16 body; 14 small.
- One-sentence subheads and captions have no full stop. Two sentences keep both.
- Tight negative tracking only on 24px and up. Numbers use tabular figures.

## Logo

- The Comma: a map pin bent into a comma (the owner's pick, Dec 20). `Logo` in `components/brand/logo.tsx` sets the mark and the name together in em, so it follows the text size it is given; the site and the app use it at `text-lead`.
- The mark takes `--logo`: blue `#3A5BFF` on light, `#7D93FF` on dark. Below 24px tall use `LogoMark small`, which drops the hole. Favicons and app icons are in `public/`.
- No band icon. The words in the band's colour are the whole answer, in the labels and the result's before and after rows. The owner found the old rings icon, the old "Found your …" wording and then the status dot AI-looking (Dec 20).

## Layout

- Container 1344, 48 side padding (24 on phones). The landing alternates text in a third with a rounded panel in two thirds; each panel shows only its own step. "Swapped, not blurred" breaks the pattern once: a full-width grain band with the words on the left and two phones in 3D on the right (the owner's pick from the "Big stage" draft, with phones they asked to look 3D, Dec 20).
- The hero shows one real photo card at real size with the product's loop playing on it: clues found and named, the fix wiping in, far off. A dusk sky fills the top of the page, from behind the nav down to one hard edge rising 6 degrees with the orange horizon along it (option A "Dusk horizon", the owner's pick, Dec 20, over the earlier slash-cut band behind the card). The words sit on the sky in white; the photo breaks out over the edge onto the paper. The edge is measured, not fixed: it clears the end of the words by 72 px and the links by 96, and crosses the photo below its middle (74% down beside the words, 42% when the photo sits under them). No floating extra cards.
- At 1440 by 900 the next section's heading shows above the fold, so the page reads as more than one screen.
- The page leads with the fix (the owner, Dec 20): hero, the curved row, Believable stand-ins, Swapped not blurred, Every clue found, Checked again after the fix, Privacy, Limits, and the closing at the top of the footer. The attack is the proof, not the pitch. Every call to action says "Fix a photo". The page never says "safe"; a photo that passes is "ready to post".
- Under the hero sits the curved row: ten photos stream round the inside of a cylinder, each with a clue an AI can read (a street sign, a plate, a house number, a landmark). The owner picked the row on 21st.dev and sent the photos. "A photo can say where you live" and one line sit above the row (the owner's call, Dec 20), so the photos read as examples of what gives a place away rather than a gallery, and the words fill the gap under the hero. They never sit over the photos, and the swelling ends stay clear of them on a phone.
- The hero and the curved row are two plain sections that scroll with the page. Nothing pins, dims, fades or slides over the hero. The owner, Dec 20, saw the earlier slide-over mid-scroll at about 1900 px wide and found it broken: the copy had scrolled under the nav, the left side stood empty, and the slanted edge cut the held photo in half. Before that, the photo flying into the row didn't land either. With the words above it the row no longer has a slanted top edge, which would only have cut empty space.
- The app: on desktop the photo fills the left column and the words and actions sit centred beside it; on phones they stack, with the actions in a bar at the bottom.
- "Checked again after the fix" shows the boarding pass in a before-and-after slider between the two answers: the first try beside the original's side, the second, "Far off", beside the fixed side, so dragging the divider puts the evidence under your hand (the owner's pick of the closing sections, Dec 20). No card round it, and no abstract dial.
- One primary action per view, at most one secondary beside it. The hero's secondary is a text link.
- The privacy level is a sliding pill, Normal, Strong, Max, names only, like a model's effort picker (the owner's pick, after chatcn's reasoning-effort control). The knob can be dragged as well as tapped, with some tension (the owner's ask): it sticks a little at each level, squashes against the ends if pulled past them, and springs to the nearest level when let go; the level changes on release. It never lists what a level changes or hides. Normal is the default. In the app it sits above "Fix quietly" on desktop and under the clues on phones, so the action bar stays short. Picking Max shows one line, "Max changes more of the photo. It may look edited.", and the button reads "Fix with Max". On the landing it sits beside the closing's button, on the dusk, and the choice rides on the link (`#/check?level=max`).
- In the app's steps photos fit under a height cap at their own ratio. The endings (the result, "can't hide" and "couldn't check") run the photo edge to edge instead (option C "Full bleed", the owner's pick, Dec 20): on desktop it fills the left of the screen at full height, as wide as its ratio allows up to 62% of the window, and stays put while the words beside it scroll; on phones it runs to both edges above the words. The result's photo is the compare slider, with the after label in its corner. A screenshot keeps its phone shape on a sunken fill.
- In an ending each clue is a pair of crops, before and after, cut from the two photos, with the fix named under it. "Can't hide" lists what still shows first and says in one sentence what was swapped and what still gives the place away. The result reads the two tries in one line, the second first.
- "Share original anyway" asks "Which one goes out?": the fixed photo and the original side by side, the fixed one first with a blue ring, each with its label, so the difference shown is the AI's answer, not the look. "Share fixed photo" is the filled button.

## Shape and space

- 4px spacing scale. Generous white space between sections (96 to 128 on the landing).
- Radius 12 to 16 for cards, panels and photos; 8 for controls and the verdict label on its own. No pills for the verdict: on a photo its label takes the photo's corner, and on an edge-to-edge photo it has no outer radius and rounds only its inner corner (10). The phone frame is a physical object and keeps its own corners.
- 1px hairline borders (`--hairline`) mark cards on cards.
- Shadows: `--shadow-deep` (two long layers) on the hero photo only; `--shadow-card`, small and neutral, on product cards in the panels and on raised buttons; chips and the slider handle keep their own small two-step shadows; `--shadow-glass` on the nav; `--shadow-float` on dialogs and menus. Panels stay flat.
- Angled edges: the hero sky's lower edge, the grain band's edges and the closing's top edge run at 6 degrees, drawn with `clip-path` so nothing inside is skewed.

## Components

Buttons (`primary`, `onBlock`, `secondary`, `ghost`, `link`; sizes `sm`, `md`, `lg` for the landing, `tall` for app actions), HoverArrow (the hero's text link only), Reveal, Checkbox, RadioGroup (theme switch), ResponsiveSheet (dialog on desktop, drawer on phones), Toaster, Logo, VerdictChip, PhotoSlot, ClueOutline, ScanSweep (signature or ink), CompareSlider, Bleed, CropPair and CropList (the endings), WhichOneGoesOut (the share prompt), RideScreen and ScreenShot, Findings, StepList, PhoneFrame, Phone3D (the landing's two phones in real 3D), PrivacyLevel (the sliding pill), TiltedGridHero (the curved row, from 21st.dev). See `components.md` for where each comes from.

## Motion

- The scan and the verdict: the sweep while a scan runs, clue outlines appearing, the verdict label's letter roll when the band changes.
- The hero loop: found, the fix wipes across, far off, then a fresh scan, about 11 seconds, only while on screen. The sky inside the hero drifts slowly (22s a pass); its edge never moves. The closing's sky is still.
- Scroll reveals: a 16px rise and fade, 700ms, once, only for what starts below the fold, so nothing in the first view blinks.
- The curved row streams right to left, one tile every 4 seconds, transform only. Under reduced motion it pauses as a finished still. The level pill's knob moves on springs, stiff while held and a little bouncy when let go, and jumps under reduced motion.
- Hover: colour on links and buttons, a 0.98 press. One chevron on the page, on the hero's text link.
- One curve, `cubic-bezier(0.22, 1, 0.36, 1)`, plus an in-out curve for the sweep, the wipe and the drift. Animate transform, opacity, colour and clip-path only. Under reduced motion the hero holds its far-off frame, the gradient holds still, nothing is hidden for a reveal and the sweep isn't drawn. Details in `motion-spec.md`.

## Photos and slots

- Sample photos are AI-made, with made-up places, names and people (`assets.md`). Each has an original and a fixed version with the same framing, so only the pixels inside each clue change. Text in a sample reads sharp and without glare, because the close-up crops show it large.
- A clue's badge sits on its box's top-left corner. Where boxes crowd, as on the boarding pass and the ride screenshot, the clue's `b` in `samples.ts` moves the badge to another corner, to the middle of the box's left or right side, or just past the end of its line (`out`, or `out-top`, level with the top corners, for a line with another one close under it), so no two badges touch and none covers the words it marks. A box near the photo's edge never pushes its badge past it: the badge stops 2px inside. A phone-size screenshot uses a smaller badge (16px), on every step and in the result's before and after pair.
- The ride sample is a screenshot drawn in code (`RideScreen`), scaled into any slot by `ScreenShot`, so its clue boxes line up at every size.
- A slot with no picture is one flat fill (`--slot`) at the photo's ratio with no text inside. What goes there is in `data-slot`.
