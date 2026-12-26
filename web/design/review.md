# Review log

Stage 4. Screenshots of each round are in the project files at `/mnt/project-files/wireframe/rounds/`, at 375, 768 and 1440. Rounds 0 and 1 are light only; round 2 adds dark mode.

## Round 0 · builder's own pass (before any judge)

Fixed:
- Hero phones: a dead band between the text and the button, and text that rendered under 11px at the 0.72 scale. They now carry real rows (clues by type; before and after bands; show changes), and every size inside is 16px or more (11.5px on screen).
- Phones at 375: the hero phone ran into the next heading. It now rises from the block's bottom edge, cropped by it.
- Tablet at 768: nav links wrapped into three lines. Links now show from 1024 up, with the menu button below.
- The hero button's green text rendered near-black: `tailwind-merge` read `text-lead` as a colour and dropped `text-brand`. Fixed in `cn()` by teaching it the named type sizes.
- Type sizes cut to five per breakpoint (desktop 14 / 16 / 20 / 40 / 60, phones 14 / 16 / 18 / 32 / 40).
- Clue badges were cut by photo edges or overlapped each other; boxes moved.
- Shared links like `#/check?sample=porch` did not route (wouter's hash hook expects the query before the hash). Replaced with a small hash router that keeps the query inside the hash, and the flow restarts when the query changes.
- Desktop app: actions were pushed to the bottom of the panel, far from their content. They now follow the content.
- Tall photos (the 9:19.5 screenshot) pushed the words off screen. The photo now fits under a height cap at its own ratio.

## Round 1 · Judge B

A fresh general-purpose agent on a different model (Sonnet), given only the screenshots, the hierarchy map, the manifest and the kit's rubric, without the builder's opinion.

```
Round 1: Hierarchy 3 · Fit 3 · Slop 3 · Craft 3 · UX 3 · Technical 3 · Motion 3 (provisional, stills only)
Overall 6/10 · Signal fidelity about 60%
```

Fixed this round, in unslop's order:
- **Spacing:** the desktop app's photo panel touched the header rule; it now sits 24px below it, and the words column is centred against it.
- **Colour:** the disabled "Agree and check" was a washed green; it is now a plain surface step with muted text.
- **Copy:** three headings used the "X, not Y" pattern. "Proved, not promised" became "Checked again after the fix", and "Nothing looks edited" (a promise not yet tested) became "Believable stand-ins". "Post the photo, not your address" and "Swapped, not blurred" stay: they are the product's own lines from the plan. The found screen no longer promises "nothing looks edited".
- **Type:** two-line section headings had a 0.95 line height (a 38px mobile leading leaked into the 40px size). Fixed to 44px. App headlines on desktop now use the 40px step, so the verdict is the screen's L1.
- **Layout:**
  - Phone consent showed one fact and hid the 18+ box under the action bar. The photo now steps aside on that screen, all four facts show, and the 18+ box sits right above the button it unlocks.
  - The intro under the hero is centred, like Signal's "Why use Signal?".
  - The privacy band was three equal icon columns (a template). It is now a heading in a third beside three rows.
  - Panel objects were small in their panels: the band dials, the compare slider and the screenshot pair are larger.
  - "Front porch" looked pre-selected on the start screen; nothing is selected until you pick.
- **Details:**
  - Soft drop shadows were removed from cards and slots. The phone frame keeps a lighter one, because it is a physical object.
  - The proof dial's centre dot read like a map point; it is gone.
  - Band cells use short words on phones so they never wrap.
- **Visuals:** the hero phones' empty space is filled with real rows ("Location in the file", "Show changes").
- **Motion:** the scan loop told only half the story. It now goes checking, then clues one by one, then found your block, then fixing quietly, then far off, about 11 seconds, paused off screen, and still under reduced motion.

Laptop widths, after checking the preview in the artifact viewer (about 1200 wide):
- The hero pair collided below about 1300 wide and pushed the page sideways at 1024. The hero column is now a size container: the pair shows when it has 640px, otherwise one device. The directions board follows the same rule inside its frames.
- The scan loop's findings card shows from 1280; below that the photo and the verdict chip carry the loop on their own.
- The screens board shrinks its phones on phone-width screens, so no page scrolls sideways. Checked every route at 375, 768, 1024, 1200, 1280 and 1440 with clipping turned off.

Rules on main (AGENTS.md and SKILLS.md, merged after this branch started):
- Added the fourth verdict, "We couldn’t check this one", as its own screen (board 09 and `?step=unknown`). It never reads as a pass.
- The result and "can’t fix" screens now say what the photo was tested against, as a row under the before and after bands.

Not taken, with reasons:
- *"Make every section a full-bleed band":* signal.org's information sections are inset rounded panels (measured: two thirds wide, radius 16). The reviewer thread's checklist asks for the same.
- *"About seven hues":* there is one accent. Red, amber and green are the three verdict bands and appear only on verdicts. The pastels are panel fills, as on signal.org.
- *"Labels around 3.5:1":* measured, not estimated from JPEG: muted text `#6b6d64` is 5.1:1 on the page and 4.8:1 on the raised band. Disabled controls are exempt, and were restyled anyway.
- *"Enlarge the hero phones about 140% and tilt them":* direction A is the tilted, overlapping version. The owner chooses between A, B and C. At 1.0 scale the pair would not fit the 640px block.

Still open:
- Builder's fidelity estimate, harsh: about 70% against the 95% target. Composition and rhythm are close to signal.org. Colour departs on purpose in B, and empty photo slots can't match Signal's rich product shots.
- Judge A: the reviewer thread, which checks against the kit's rules. Its verdict replaces impeccable's, which is not installed here.
- Dark mode, real photos, the deep fix's screens.

Stop reason: hand-off for review (one judged round in this session's budget).

## Round 2 · reviewer thread (judge A) and the owner's palette

The reviewer thread checked commit `1e27ff7` against the kit's rules and passed it with six fixes:

```
Round 1 (judge A): Hierarchy 4 · Fit 4 · Slop 5 · Craft 4 · UX 4 · Technical 4 · Motion 4 · PASS with 6 fixes
Signal fidelity about 80%
```

The six fixes:
1. **Desktop check flow, photo in a frame inside a grey panel:** the grey panel is gone. The photo fills the left column at its own ratio, capped at the window height, and the words and actions are centred against it. The start step uses the same 4:5 stage, so nothing jumps between steps.
2. **Hero at 768, one phone centred under left-aligned text and cut mid-row:** the column is wide enough for the before and after pair at 768, so the pair shows, aligned to the text's left edge, and hangs past the block's bottom edge into the white space as on signal.org.
3. **Hero at 375, phone cut mid-row:** the block now crops the phone exactly on the line under "After the fix", so a whole row ends at the edge.
4. **Seven text sizes on the landing:** five per width, the hero phones included. Desktop 60, 40, 20, 16, 14; phones 40, 32, 18, 16, 14. The one exception is the 11px digit inside a clue badge, which is a marker, not text to read.
5. **Trailing full stops:** dropped from every one-sentence subhead, lead and caption. Lines of two sentences keep both stops; a few were rewritten as two plain sentences.
6. **Board 04, clues under the "Fix quietly" bar:** on phones the found step's lead is shorter, the photo's cap is 240px and the clue rows are denser, so all three clues end above the bar.

The owner then approved a new palette and style (Dec 20), applied together with the fixes. Details are in `design-brief.md` and `DESIGN.md`:
- Ink `#0A2540`, paper `#F6F9FC`, white cards; one blue accent `#3A5BFF` for buttons and links only.
- Verdicts as tinted chips: far off blue, your town amber, your block red. No traffic-light green.
- One signature gradient. It sits on the scan sweep, not the hero: a gradient hero is the most common AI-template look, and on the scan it means the AI is looking. It appears only while a scan runs.
- 600 weight, sentence case, 12 to 16 radii, 1px hairlines, soft navy shadows on raised cards and dialogs.
- A navy dark mode. It follows the system, with a System, Light, Dark switch in the footer.
- Motion only for the scan and the verdict, so the hero's entrance fade was removed.
- The three hero directions and `#/directions` were removed, since the new palette replaces all three.

Checked after the changes:
- `npm run build` passes.
- No page scrolls sideways at 375, 768, 1024, 1200, 1280 or 1440, with clipping turned off.
- Contrast, measured from computed colours on the landing, the screens board and every check state, in light and dark: no text below 4.5:1, or 3:1 at 24px and up.
- Text sizes measured per width, as in fix 4.
- The gradient appears only in the sweep; weights in use are 400, 500 and 600; no "safe" in the copy.

## Round 3 · the Stripe feel

The owner looked at the round 2 preview and said it didn't have the Stripe feel. Their app was in dark mode, so the preview opened as a flat navy block with one phone. Changed:
- The page opens light whatever the device says; dark is a saved choice in the footer (Light, Dark, System).
- Hero: the signature gradient as a slow mesh in a band that runs up behind the see-through nav, its bottom edge cut at 6 degrees; a pill eyebrow; the headline at 72 with -0.04em tracking from 1280.
- Hero product: three layered cards at real size instead of one phone. The found card sits at the back with its verdict chip in its header; the fixed card covers only the lower half of the photo behind it, where no clue sits; a hidden-data card overlaps from the left when there is room.
- Navy is a contrast band further down: the privacy section, both edges at the hero's angle, using the dark tokens inside the light page.
- Micro-UI: slider tags are white pills with hairlines; the divider and handle have layered shadows; clue boxes are 1.5px with a faint fill; verdict chips have a 1px top highlight and a two-step shadow; panels and cards have hairlines; product cards in the panels float with `--shadow-deep`.
- Motion: the mesh drifts (22 to 34s a pass); blocks below the fold rise in once; primary links and buttons have a hover arrow. Under reduced motion none of it runs. The landing's scan loop sweeps in ink, so the gradient appears once per screen.
- Section eyebrows (How it works, The fix, The proof, Screenshots, Privacy, Limits).

Checked:
- `npm run build` passes.
- No page scrolls sideways at 375, 768, 1024, 1200, 1280 or 1440, with clipping turned off.
- Text over the moving mesh, measured from pixels with the text hidden, at five points of the drift, five widths, light and dark: lowest 5.1:1 (the nav button), the lead 5.7:1, nothing below its threshold.
- Navy band text, measured from pixels: lowest 8.1:1. The CSS-based audit can't see the band (it is a clipped sibling layer), so it reports false failures there; everything else passes in light and dark.
- Text sizes per width: 72 or 60, 40, 20, 16, 14 on desktop; 40, 32, 18, 16, 14 on phones; plus the 11px badge digit.
- Reveals: 15 blocks start hidden below the fold; none is still hidden after scrolling the page.
- Capture tip: take full-page screenshots with reduced motion, or blocks below the fold will still be waiting to rise in.

Still open:
- Real photos and the deep fix's screens.
- Judge A's review of rounds 2 and 3 together.


## Round 4 · real visuals, frosted nav, slop sweep

The reviewer failed round 3 (`fc96b65`) on slop, with notes in the project's wireframe-review folder. The owner flagged the same hero pill, disliked the floating card stack, asked for real visuals that catch a judge's eye and for a rounded frosted-glass top bar, and picked the Comma logo.

The reviewer's eleven items:
1. **Hero pill:** gone.
2. **Section eyebrows:** all gone; headings stand alone.
3. **Chevrons on buttons:** none on buttons. One chevron left on the page, on the hero's "Try this photo" text link.
4. **The same before and after in every section:** each block now shows only its own step, on different material. Hero: the porch photo's whole loop (clues named, the fix wipes in, far off). "See it the way an AI does": the find step only, on a boarding pass, with numbered boxes and a list. "Believable stand-ins": 2× crops of the street sign and house number, original to fixed. "Checked again after the fix": the proof dial. "Swapped, not blurred": a ride app screenshot drawn in code with an Original/Fixed toggle.
5. **Crowded hero cards:** one photo card; the shield card and the stack are gone.
6. **Glow-blob mesh:** replaced by one crisp-edged band of the gradient with a hard 6 degree lower edge, clipped away from the text column. Only the gradient inside it drifts.
7. **Labels:** plain "Original" and "Fixed" (captions under the app's slider; a plain header row over the crops). No pill around "Show changes". Pills only for verdict chips.
8. **Shadows:** the long `--shadow-deep` on the hero photo only; small neutral `--shadow-card` elsewhere.
9. **Panels:** card, raised, pale blue, card. No two neighbours share a fill; violet and cyan are retired.
10. **Privacy band icons:** plain 20px line icons, no tiles.
11. **Slot fills:** one flat `--slot` fill for anything without a picture. The product no longer shows grey boxes: the start tiles and the ride sample show pictures too.

Also this round:
- Real visuals: AI-made sample photos with made-up places, names and people (`assets.md`), a fixed version of each, and a ride screenshot drawn in code whose clue boxes are measured from the drawing.
- Nav: a floating rounded bar of frosted glass, inset from the edges, sticky; the page's one glass element (`DESIGN.md` updated).
- Logo: the Comma logo set (favicons, app icons, `Logo`); the three rings stay as the band icon on chips, result rows and the proof dial.
- The consent screen's shield icon became a paper plane, matching the privacy band.

Checked:
- `npm run build` passes.
- No page scrolls sideways at 375, 768, 1024, 1200, 1280 or 1440 (landing, porch result, screens board), with clipping turned off.
- Contrast from pixels with the text hidden, at five widths, light and dark, at three points of the band's drift: nav and hero text lowest 5.1:1 (the "Check a photo" button), verdict chip letters 6.2:1. White "Original" and "Fixed" labels on the photo fell to 1.9:1 over a bright sky at 375, so they moved under the photo as captions.
- Text sizes per width: 72 or 60, 40, 20, 16, 14 on desktop; 40, 32, 18, 16, 14 on phones; plus the 11px badge digit. Text inside the drawn screenshot is the screenshot's own.
- Reduced motion: no animation runs, the hero rests on its far-off frame, and nothing on the landing stays hidden except the unselected screenshot of the toggle.

Still open:
- The deep fix's screens.

The reviewer then passed this round on slop; its polish notes follow.

## Round 4 polish · the reviewer's five fixes

The reviewer passed round 4 (`e51f815`) on slop and listed five polish fixes, with notes in the project's wireframe-review folder.

1. **Sign glare and a soft house number:** the image model redrew the sign face without its glare and the plaque sharp; only those pixels went back into the photos and crops, lined up to the original. The house number crops are now 3× (504 × 300), cut from a 4× redraw, so the digits read as they should.
2. **The hero gradient:** the diagonal band showed as a triangle left of the photo and a slab behind the nav. The gradient now fills the rounded panel the photo sits in, with an even margin all round (16, 20, then 28 from 1280) and concentric corners (28, 32, then 40 around the photo's 12). None of it reaches the nav or the text, on phones too, and the drift stays inside the panel.
3. **The "checked again" panel:** the dial card grows to 460 wide with a 288 dial (224 on phones), so it holds the panel instead of floating in it.
4. **Boarding pass markers:** a clue can now place its badge (`b` in `samples.ts`). The barcode's badge sits mid-left and the name, route and booking code badges mid-right, so no two badges touch, on the landing at 1440 or in the app.
5. **The gap under the hero:** tighter bottom padding, so at 1440 by 900 the "Why check" heading is in view (its top at 826).

Checked:
- `tsc` and `npm run build` pass.
- No page scrolls sideways at 375, 768, 1024, 1200, 1280 or 1440 (landing, porch result, screens board).
- Contrast from pixels with the text hidden, at five widths, light and dark: 52 text items, none failing; lowest 5.1:1, the "Check a photo" button.
- By eye: the hero in light, dark and on a phone; the pass scan at 1440; the dial; the app's porch and pass find steps and the porch result with the retouched photos.

Still open:
- The deep fix's screens.

## Round 4 · the owner's notes on the polish

The owner looked at the polish build and asked for three changes:

1. **The hero gradient:** "I like this spike more than that framing around the image." The diagonal band is back: a slash-cut left edge, a lower edge rising 6 degrees, and the band running up behind the nav, as in `e51f815`. The photo goes back to 472 wide with 16 corners. The tighter spacing under the hero stays, so "Why check" still shows at 1440 by 900 (its top at 806).
2. **The nav glass:** "the frosted glass should be more opaque." `--glass` goes from 72% to 88% white (62% to 86% navy in dark mode), with a stronger blur (`backdrop-blur-2xl`). The band now only tints the bar.
3. **"Checked again after the fix":** the owner flagged the rings dial in its white card on the tinted panel. It is now the fixed boarding pass with its two answers beside it, "Before the fix" (found your town) and "After the fix, same AI" (far off), as verdict chips set straight on the panel. Once the block is on screen, one ink sweep crosses the photo and the second chip rolls from checking to far off. The dial and the unused `BandDial` are gone.

The reviewer's optional note on the gradient frame no longer applies, because the frame is gone.

Checked:
- `tsc` and `npm run build` pass.
- No page scrolls sideways at 375, 768, 1024, 1200, 1280 or 1440 (landing, porch result, screens board).
- Contrast from pixels with the text hidden, at five widths, light and dark, across the band's drift: 52 text items on the nav, hero and app result, none failing; lowest 5.1:1, the "Check a photo" button. The labels on the tint panel use `--ink-2` (6.2:1 light, 6.7:1 dark), since `--ink-3` comes to only 4.3:1 there.
- By eye: the hero at 1440, 1360, 1024 and on a phone, in light and dark; the second check at 1440 (mid-sweep and landed), 1024, 768 and on a phone.

## Round 4 · the owner's comment on the verdict badge

On the preview, the owner commented on the scan loop's chip: "this verdict badge after checking is a bit ai looking. I think its the wording and that icon after". The chip now reads as a plain status: a dot in the band's colour and the answer itself, "Your block", "Your town" or "Far off" (it said "Found your block" with a three-rings icon, and a check for far off). The same dot and words are in the app's before and after rows. "Checking" keeps its typing dots. The owner also asked to keep light as the default and not do system, so the footer switch is Light or Dark only.

## Round 4 · the owner's row, the fix-first page and the privacy level

The owner asked for three things after the badge change, all built in one pass:

- **The curved row.** The owner's pick from 21st.dev (TiltedGridHero), "in one of the parts when you scroll down". It sits under the hero with "A photo can say where you live" above it, and it now shows the ten Unsplash photos the owner sent, each with a clue an AI can read. The boarding pass and the ferry tickets showed real people's names, so those names (and the tickets' QR codes) were redrawn as stand-ins, only in those pixels. The photographers are credited in the footer. The words moved out of the band and above it, because on a phone the band's swelling ends reached the last line.
- **Lead with the fix.** "Aim it more towards ... fix the photo so its safe to post". The page now opens on the fix (stand-ins, then screenshots), and the attack comes after as the proof (clues found first, checked again). Every call to action is "Fix a photo". The page still never says "safe".
- **The privacy level.** The owner remembered a min, normal and max slider. The plan has Normal, Strong and Max. The owner asked for it to read like a model's effort picker, naming the level and never what it hides, and picked the "Sliding pill" from the animation board. It is in the app's found step and beside the closing band's button. Max shows one warning line before it runs, as the plan asks.

Checks: no sideways scroll at 375, 768, 1024, 1200, 1280 and 1440 on the landing, the result and the screens board; contrast 0 failures out of 60 on the new words, the pill (lowest 4.57:1, unpicked names on the light track) and the footer credits.

The reviewer's two fixes from the b2e2ff6 pass are in the same round:

- `pass-fixed.webp` was a whole new render (8.9% of pixels changed, across the whole frame). It is now the original pass with only the four clue areas laid in, lined up and colour-matched: outside the clue boxes, 0.3% of pixels differ by more than 8/255, and that is compression.
- "Checked again" now shows the fix: the fixed pass wipes in over the original with the hero's white edge ("Fixing quietly"), then one ink sweep ("Checking"), then "Far off". No "Swapped" tags, so the clue boxes still aren't repeated per section.


## Round 5 · the owner's notes: hand-off, draggable pill, clearer glass, cleaner analysis

The owner looked at the round 4 build and asked for four changes:

1. **The hand-off.** "Some sort of animation from the header to that carousel, it looks a bit weird." The row now waits with its centre tile empty. As the page scrolls, the hero's photo finishes its fix, drops its marks and chip, shrinks and lands in that tile, and then the row starts to stream. The flight follows the scroll (no timer), so scrolling back reverses it; once it lands, the hero is restored for anyone who scrolls back up. Under reduced motion nothing flies and the tile already holds the fixed photo. The row's words moved below the band, so the flight has a clear path.
2. **The pill.** "I like that effort thing but I want it to be slidable with some tension." The knob drags: it sticks a little at each level and hurries through the gaps, squashes against the ends if pulled past them, and springs to the nearest level when let go, a flick carrying it one further. The level changes only on release. Taps and the arrow keys work as before.
3. **The glass.** "The frosted glass has to be more clear, not opaque." This reverses round 4's 88%: `--glass` is 56% white (64% navy in dark mode), the blur stays and saturation goes up to 180%, so what passes behind shows through as colour while the words stay readable.
4. **The analysis.** "The analysis part is sloppy", read as "Every clue, found first". The numbered boxes, badges and findings card are gone. Each clue is a yellow highlighter stroke drawn along its line of the pass, in reading order, under one ink sweep, and the photo is cropped closer so the marks are larger. The list beside it is plain text with a yellow swatch per clue. In the app, the pass's clue boxes no longer overlap and their badges sit just outside the words.

Found while building: under reduced motion the curved row stacked every tile in the middle, because the global reset made the tiles' animations finish. The tiles now pause where they stand.

Checked:
- `tsc` and `npm run build` pass.
- No page scrolls sideways at 375, 768, 1024, 1200, 1280 or 1440 (landing, porch result, screens board).
- Contrast from pixels with the text hidden: 104 text items (the row's words, the clue list, the closing band, and the nav at five scroll depths over the hero band, the row, the panels and the navy band) at 375, 1024 and 1440, light and dark. None fail. Lowest 4.57:1, the unpicked pill names (unchanged); the nav's lowest is 5.7:1, the wordmark over the navy band in dark mode.
- The pill, by script: a slow drag lands on Strong, a pull past the end lands on Max with a visible squash, a flick from Max lands on Strong, a short drag snaps back, a tap, the arrow keys and a drag from another level all work, the closing link carries the level, and no inline styles are left at rest.
- The hand-off, frame by frame at 1360, 1024, 1440 in dark mode and on a phone: the card clears the neighbouring tiles, the landing swap is seamless, and the top of the page shows the hero on "Far off" again.
- Reduced motion: no flight, a still row with the porch photo in its tile, and a knob that jumps.
- By eye: the glass over the band, the row and the navy band, light and dark; the highlighter at 1360, 1360 in dark mode and on a phone; the app's pass found step.

The reviewer passed this build and gave three small notes, done in the same round:

- The title said "found first" though the section now comes after the two fix sections, so it is "Every clue, found". The order stays, since leading with the fix is the owner's call.
- The cream "Your town" chip sat right under the barcode's yellow block and read as part of the highlighting. It now sits top left, on the dark backdrop above the pass, a size smaller on phones so it clears the pass's corner (it only touches the blank corner on a 320-wide screen).
- The row photos' credits were already in `assets.md`, with each photographer and photo ID.

## Round 5 · the owner's note on the hand-off

The owner tried the hand-off and wrote "I don't like the transition much". Three replacements went to the owner: the row slides over the hero, the scroll turns the row, or the photos flip in. The owner picked the first, the recommended one:

- The hero holds still once all of it is on screen, and the row's section slides up over it like a sheet. The sheet's top edge rises 6 degrees, like the hero band and the navy band. As it is covered, the hero sinks back, with a soft shadow along the edge.
- The sheet's paper is clear at rest and fades in over its first 40px of overlap. An opaque sheet cut the hero photo's long shadow along the slanted edge before anything moved.
- The flight and its parts are gone: `handoff.ts`, the hero's flight layers and the row's `holdImage` and `hold`. The row's reduced-motion fix stays.
- The hero band is now measured from layout sizes and the stack's place on the page, so pinning and shrinking can't throw it off.

Checked: `tsc` and the build pass; nothing scrolls sideways at six widths; filmed at 1360, 1024, 1440 in dark mode and on a phone, where the tall hero scrolls until its bottom reaches the screen's bottom and then pins; under reduced motion nothing pins or sinks and the row is a still band; no page errors.

The reviewer passed it and flagged three things on phones, plus one optional note at 1360. All four are done:

- On phones the hero is taller than the screen, so it scrolled off half covered, and a dimmed "Fix a photo" rode up under the nav looking disabled. Now a hero taller than the screen holds still only after its buttons have scrolled away at full strength. The sheet covers just the photo, and the hero only dims while it is pinned (down to 20%). The 4% shrink is gone too, since the card the owner picked from said nothing shrinks.
- A sliver of the photo's top corner peeked past the slanted edge. The photo now fades out over the last third of it still showing.
- The edge shadow read as a grey haze on phones. It is now 16px and lighter there, and 40px from md up.
- At 1360 the straight edge cut the row's swelling left end. The row now sits a quarter of the slant lower.

Checked again: `tsc` and the build pass; nothing scrolls sideways at six widths; filmed at 375 by 812, on an iPhone 13 and at 1360; reduced motion is unchanged (nothing pins, the row is still).

The reviewer then sent two optional notes, both done:

- During the fix wipe, a label half-revealed against the next one read "Swumber". The labels no longer ride the wipe: the clue names fade out in 150ms as the fix starts, before the edge reaches them, and "Swapped" fades in once the edge has passed every box.
- At the last pinned frame, a few pixels of a "Swapped" tag peeked under the sheet's edge on a half-faded photo. The photo now fades while the sheet covers its top half and is gone with a quarter still showing; the tag sits a fifth of the way down, so it fades whole.
- Found while filming: when the loop restarted, the fixed photo cut out at once instead of fading, because its wipe snapped shut. It now stays uncovered while it fades.

## Round 5 · the owner's screenshot mid-transition

At about 1900 px wide the owner caught the transition halfway and asked why it looked that way. The cause: the whole hero, words included, held still and greyed out while the row's slanted edge climbed over it, and at that width the 6° edge rises about 200px across the screen, so it sliced through the lead while covering the photo.

- The headline, lead and buttons now keep scrolling like the rest of the page while the photo and band hold still. A scroll-driven animation (`animation-timeline: scroll()`) moves them up by exactly the scroll, so they never lag. The edge never reaches the words.
- Nothing dims any more. The photo is covered like a card and fades at the end.
- Where scroll timelines don't exist, each block of copy fades out over the 72px before the edge would reach it, so it is never sliced.

Checked: `tsc` and the build pass; filmed at 1895 by 886, 1440 by 900, 1280 by 720 and 1024 by 768, and with scroll timelines switched off; phones unchanged (they pin after the buttons have scrolled away, at 375 by 812 and on an iPhone 13); under reduced motion nothing pins and the copy has no animation; nothing scrolls sideways at six widths with motion off, or at four with it on; the "Swapped" tag is never cut while the photo shows, at 375, on an iPhone 13 and at 1360.

## Round 5 · the owner's pick for the verdict

The owner called the verdict pill (a dot and "Far off" floating over the photo) "so ai". Three replacements went to the owner on a board, each on the hero photo before and after the fix: a scale along the photo's bottom, a caption under the photo (recommended), and a flat label in the corner. The owner picked the label in the corner:

- The verdict is a flat tinted label, flush in the photo's corner: no pill, no dot, no shadow. Its outer corner follows the photo's radius and its inner corner is softer. The band tints and inks are unchanged, and its words still roll when the answer changes.
- Hero: bottom left. "Every clue, found": top left, where the reviewer moved it away from the barcode's yellow. App: bottom left; on the result's before and after slider it sits bottom right, over the fixed half the answer is about; under a narrow phone screenshot it sits in the middle of the bottom edge.
- Off a photo ("Checked again after the fix") it is a plain rounded label.
- While a check or a fix runs the label turns ink with the typing dots, as before.
- The status dot (`BandMark`) is gone everywhere, including the result's before and after rows, which now show the words in the band's colour.

Checked: `tsc` and the build pass; nothing scrolls sideways at six widths; captured the hero on its found and far-off beats at 1360, at 375 and at 1440 in dark mode, both landing sections, the app's found and result steps at 1360 and 375, and the phone frames on the screens page. The colours are the old chip's, so contrast is as before.

The reviewer passed it with two notes, both done:

- On the ride screenshot at 375, badges 2 to 5 piled onto each other over the pickup card and covered the words they mark. Each now sits just past the end of its line: 2 after the address, 3 after the driver's name and raised into the gap above the plate line, 4 after the plate; 5 stays on the photo's corner. The address box now fits the fixed address too, which is a little longer, so on the fixed side its badge never covers the last letter. On a phone the result's before and after pair uses the smaller 16px badge, like the other steps of a phone screenshot, and the found step keeps the screenshot at the same height as the steps around it (320px): at 240px it was too narrow for its badges.
- Exactly two label sizes: `hero` (15px) on the landing's photos (the hero, "Every clue, found" and "Checked again") and `app` (13px) everywhere in the app, at every width. Before, the app's label was 16px on a desktop and 13px on a phone, and "Every clue, found" switched between 15px and 16px with the width. At 1440, "Every clue, found" is now a step larger than the app's label, not smaller.
- Found while checking: a badge on a box close to the photo's edge was cut by the edge (the street sign's 2 lost up to 4px on a phone, the map's 1 up to 3px). Badges now stop 2px inside the photo.

Checked: `tsc` and the build pass; no badge is cut by a photo's edge on any sample or step at 375, 1360 and 1440, or on the screens page; captured the ride screenshot's found, fixing and result steps at 375 and 1360 and its frame on the screens page; label sizes measured on every page at 1440 and 375 (15px on the landing, 13px in the app); nothing scrolls sideways at six widths, or on the screenshot's steps at 320, 375 and 390.

## Round 5 · the owner's second mid-scroll screenshot

At about 1900 px wide the owner caught the slide-over mid-scroll again, and it still looked broken: the headline had scrolled up under the nav while the photo held still, the left half of the hero stood empty, and the row's slanted edge cut the held photo in half. The slide-over is gone:

- The hero and the curved row are two plain sections that scroll like the rest of the page. Nothing pins, dims, fades or slides over anything, and the scroll no longer drives any animation.
- The row keeps its top edge rising 6 degrees across the page, so its swelling left end is cut on the same slant as the hero band.
- Removed: `hero-stack.ts` (the pin, the sheet's shadow and paper, the photo's fade) and the scroll-driven copy animation in `globals.css`.

Checked: `tsc` and the build pass; filmed every 80 px of scroll from the top to below the row's heading at 1895 by 880, 1440 by 900, 1024 by 768, 390 by 844 and 375 by 812 (the hero, its photo and band move together, nothing overlaps, and the row follows below); nothing scrolls sideways at six widths.

## Round 5 · the owner's three 21st.dev picks

From five suggestions the owner picked three (Dec 20): a magnifier on the stand-in crops, the name set large in the footer, and a drop zone on the desktop start screen. The 21st.dev code needs a sign-in here, so each one is rebuilt from the component's description, in CSS with no animation library, in the site's palette:

- Magnifier: a round lens follows the mouse or pen over each stand-in crop and shows it 2.5 times closer, so anyone can look for seams. It has a paper ring, a hairline and the floating shadow, and it is the cursor while it shows. Touch screens keep the plain picture, so a finger still scrolls the page. It stays off the result step, where the whole photo is the before and after slider's drag area.
- Footer: the name runs as wide as the page along the footer's bottom, white at 20% fading to nothing into the navy, with no status line. The small name above the credits is gone, since the big one says it.
- Drop zone: the desktop start screen's empty frame is now a real drop zone. Drop a photo on it, or anywhere on the page, or click it to choose one. It is a label round a native file input, so Tab reaches it and Enter or Space opens the picker, with the focus ring on the whole zone. It lights up in brand blue while a file is dragged over the page. A file that isn't a photo, or is over 40 MB, gets one line saying so. A photo moves on the way "Choose from your photos" does, because the wireframe has no checker behind it yet. Phones keep "Take a photo".

Checked: `tsc` and the build pass; the lens hovered on both crops at 1440 (light and dark) and 1024, and it leaves with the mouse; the footer name measured at 1895, 1440, 1024 and 375 (it spans the content width with no overflow) and captured in light and dark; the drop zone driven at 1440 through rest, hover, keyboard focus, a file dragged over the page, a PDF (one line) and a photo by the picker and by a HEIC dropped on the panel (both go on to the consent step); no drop zone on a phone; nothing scrolls sideways at six widths.

## Round 5 · the reviewer's three fixes and the owner's start screen

The reviewer passed the three picks with three fixes, and the owner then called the desktop start screen redundant and badly designed (Dec 20): a big empty zone, "Take a photo" and "Choose from your photos" all did the same job.

- Start (desktop): one centred column. The heading, one line ("Pick one you took where you’re standing now"), a modest drop area that is also the button that opens the file picker ("Drop a photo here or choose one", "JPEG, HEIC or PNG"), and the three samples under it. No "Take a photo" (most computers have no camera) and no separate "Choose" button. The drop area is a white card with the standard hairline and the card shadow, not a grey slab; the brand ring is kept for a file dragged over the page. Phones are unchanged: "Take a photo" leads and "Choose from your photos" follows.
- Nav over navy: the glass bar takes the dark scheme over the privacy band and the footer, so its clear white glass no longer turns muddy over navy. On the band it switches halfway down the slanted edge. On a desktop the footer is shorter than the window and never reaches the bar, so there it only matters on phones.

Checked: `tsc` and the build pass; the start screen captured at 1440 by 900, 1280 by 720, 1024 by 768 and 1895 by 880 in light and dark (no scrolling either way), driven at 1440 through hover, keyboard focus (three Tabs), a file dragged over the page, a PDF (one line), the picker (on to the consent step) and a sample; the phone start keeps its camera; the nav checked over the band's slant at 1440 and 375 and over the footer at 375; nothing scrolls sideways at six widths and no clue badge is cut by a photo's edge.

## Round 5 · the row's heading moves above it

The owner asked whether the words should go above the curved row, and approved the move (Dec 20). "A photo can say where you live" and its line now come straight after the hero, then the row. The photos read as examples of what the heading says rather than a gallery, and the empty gap under the hero is gone. The row's slanted top edge is gone too: with the words above it, the slant only cut empty space. The row's box is taller than its middle tiles, so it tucks 24 px up under the words and 64 px into the next section's top space on wider screens.

Checked: `tsc` and the build pass; filmed every 80 px of scroll from the top through the row at 1895 by 880, 1440 by 900, 1024 by 768 and 390 by 844 (the hero, the words and the row move together, nothing overlaps or pins); on 390, 375 and 768 the row's swelling ends stay clear of the line above; nothing scrolls sideways at six widths.

## Round 5 · the owner's two gradients

From four flat, print-like gradients made to avoid the soft purple glow, the owner picked two (Dec 20):

- Dusk, in the hero band: an evening sky top to bottom, navy `#0A2540`, `#1F3478`, `#4A5BB8`, then warm `#C99A7A` and `#F0C48E`, with light grain. On a desktop the band shows navy into indigo; on a phone, where the band sits lower behind the photo, the warm end shows at its foot. The sky still drifts a little; the grain stays put.
- Grain, on the app's desktop start: navy to `#2A46D8` to `#3A5BFF` at 160 degrees with stronger grain, from the top of the page down to an edge rising 6 degrees. The edge crosses the middle of the page 24 px under the drop card, so it passes behind the card's lower right and stays clear of "Or try a sample" at any width. The header and the heading sit on the band in the night scheme (the logo's mark turns `#7D93FF`, as the logo rules say on navy). The drop card grows to 760 px wide (80 px above and below its words) and the samples row to 640 px, as in the mockup; on windows under 860 px tall the card is 48 px less tall and the gaps tighten so the samples stay in view.
- Grain is one 256 px tile of black and white specks (8.5 KB, `assets/texture/grain.png`), shown at 128 px so each speck is one device pixel at 2x, blended soft-light over the gradient; `--grain` sets its strength (0.16 in the hero, 0.3 on the start). No canvas.

Checked: `tsc` and the build pass; the hero and the start captured in light and dark at 1440 by 900, and light at 1895 by 880, 1366 by 768, 1280 by 720 and 1024 by 768; the phone hero at 390; the start fits without scrolling down to 768 tall (9 px of scroll at 720); nothing scrolls sideways at six widths.

## Round 5 · the owner's 3D phones

The owner sent a screenshot of the "Big stage" draft and asked for its phones to look 3D and good (Dec 20). The draft's "Swapped, not blurred" was not on the page yet, so it is now, with the phones rebuilt:

- The section is a full-width grain band (navy to `#2A46D8` to `#3A5BFF` at 160 degrees, grain at 0.4). The heading is white and the line pale blue `#C9D6FF`; the two phones sit on the right. The Original/Fixed toggle is gone: both screenshots show at once, labelled under each phone.
- The phones are built in CSS 3D (`components/product/phone-3d.tsx`). The front is the 390 by 844 screen in black glass inside a thin metal rim. Behind it a band 36 px deep runs round the sides: four flat sides and twelve thin facets per rounded corner, with the side buttons standing out of it and thin antenna breaks across it. The band's cross-section is flat with rounded edges. Every facet is lit once, in code, for one camera: dark blue-grey titanium reflecting a dim room, the blue backdrop, a soft key light from the upper left and a strip light from the right. The browser only draws it in perspective; nothing moves.
- The phones face each other, each turned 24 degrees toward the other and tipped back 5 degrees, so both screenshots stay in full view. The owner asked why they were first turned the same way and picked this from three other stances (Dec 20; facing each other, the fixed one facing you with the original behind, both facing you leaning back). A soft shadow falls down and to the right, away from the key light. The pair is sized from its column; on a phone the two are a little larger for the width and sit nearer the edges so they don't overlap.
- The nav takes the dark glass over the band, as over the privacy band and the footer.
- In dark mode the screenshots follow the theme and show the dark ride app.
- The privacy pill's knob uses the surface colour, so it turns navy inside a navy band instead of staying white over its label (found by the components board).
- The animation thread's feel pass, which the owner approved, is merged (de0903d). The band's words rise in a stagger and the phones settle in, like the other sections.

Checked: `tsc` and the build pass; the band captured at 1895, 1440, 1024, 768, 390 and 375 wide, light and dark; filmed every 80 px of scroll through the band at 1895 by 880, 1440 by 900, 1024 by 768 and 390 by 844 (the phones and words reveal, the nav turns dark over the band, nothing breaks); nothing scrolls sideways at six widths.


## Round 6 · the owner's dusk hero, dusk closing and full-bleed endings

The owner picked one of three prototypes for each of three parts of the site (Dec 20):

- Hero, option A "Dusk horizon", with "a bit more orange to the gradient". A dusk sky now fills the whole top of the page, from behind the nav down to one hard edge rising 6 degrees, and the photo breaks out over that edge onto the paper. The words sit on the sky in white, the sub-line in pale blue `#C9D6FF` (the earlier grey measured only 3.9 to 4.3:1 there). The sky is warmer than the gradient the owner picked earlier: indigo `#3D50AA`, then rose `#B0708E`, orange `#F08A52`, amber `#FBB263` and a glow `#FFC879` along the edge. Its colour bands run parallel to the edge, so the orange horizon lies along all of it. The edge is measured at every width: it clears the end of the words by 72 px and the links by 96, and crosses the photo below its middle, so the photo always breaks out. The warm part starts below the links. The nav keeps its dark glass until the edge passes it. Nothing pins; the hero scrolls away like any section.
- Closing sections, option B "Dusk bookend". The second check is a before-and-after slider of the boarding pass between its two answers, the first beside the original's side and the second beside the fixed side. Privacy is three sentences set large on paper, the claim in ink and the rest in grey, with no icons; the navy privacy band is gone. The limits are four open notes in a two by two grid under dark rules; the accordion is gone. The closing moves into the footer, on the hero's dusk turned over: a 6 degree edge with the glow along it, darkening to navy, then "Fix your next photo before it goes out" with the privacy pill and "Fix a photo", the links, the Light/Dark switch, the credits and the name. The page starts and ends on the same sky.
- Result screens, option C "Full bleed" (the screenshot the owner sent matched C, not A). Every ending runs the photo edge to edge: on desktop it fills the left of the screen at full height and stays put while the words scroll beside it; on phones it runs to both edges above the words. The result's photo is the compare slider, with the "Far off" label flush in its corner and rounded only inside. Each clue is a pair of crops, before and after, cut from the two photos. "Can't hide" outlines what still shows on the fixed photo and says in one sentence what was swapped and what still gives the place away. "Couldn't check" shows the original with its label and says it never counts as a pass. "Share original anyway" now asks "Which one goes out?" with the fixed photo and the original side by side, the fixed one ringed in blue. "Show changes" and "What changed" are gone; the crop pairs show the changes instead.
- The compare slider's one lean now waits until the slider is in view, so the landing's second check leans when it is reached, not while it is off screen.
- Removed with them: the Switch and the Accordion (nothing uses them now), the slider's Original and Fixed captions, and the accordion's height animation from the feel pass.

Checked: `tsc` and the build pass. The hero captured at 1895, 1440, 1024 and 390 wide in light and dark; the hero's lines measured on the sky at seven sizes (sub-line at least 5.2:1 for 95% of its pixels, 4.7 at its worst grain speck; links 6.3; headline 7.8). Filmed every 80 px of scroll from the top through the hero and the row, and through the last sections into the footer, at 1895 by 880, 1440 by 900, 1024 by 768 and 390 by 844 in light, and 1440 and 390 in dark: nothing pins or scrolls sideways, and the nav is dark over the sky, the grain band and the closing's edge. The endings captured for the porch, the pass and the screenshot at 1440, 1024 and 390, light and dark, with the share prompt on desktop and phone; the screens board shows the new endings and prompt. No console errors, and nothing overflows from 375 to 1440.

## Round 6 · the owner's note on the theme switch

The owner said the light and dark animation broke (Dec 20). It still ran, but the switch now sits on the closing's dusk, which looked the same in both themes and filled the screen at the bottom of the page, so the circle opened over an unchanged picture. Dark now turns the dusk into night (deeper blues over an ember horizon, in the hero and the closing alike), so the circle visibly opens night over dusk from the switch, and back.

Checked: the swap filmed frame by frame at the bottom of the page at 1900 by 880, 1440 by 900 and 390 by 844 (the circle shows at every size, both ways); the dark hero and closing captured at 1440 and 390; no console errors.

## Round 7 · the owner's verdict colours

The owner said the verdict colours didn't look good (Dec 20). Three sets were rendered on the real pages next to the pale tints: A Paper (white labels, coloured words), B Ink (navy labels, coloured words) and C Dusk (solid colours from the sky). The owner picked C:

- Far off is indigo `#3D50AA` with white words, your town is sunset orange `#F08A52` with ink words, and your block is ember red `#B3261E` with white words. The closer the guess, the warmer the colour, and the colours are the hero's and the closing's own.
- The same in both themes, so the dark block no longer redefines them. Couldn't check stays a plain card, and a running check or fix stays ink.
- The orange sits well apart from the yellow highlighter in "Every clue, found", and the indigo is deeper and greyer than the button blue.

Checked: every label in light and dark, on paper, on navy and on the porch and pass photos; the hero, "Every clue, found", the second check, the app's found step, the endings and the share prompt at 1440; the words measure 6.3:1 (ink on orange) to 7.2:1 (white on indigo); no console errors.


## Round 7 · the owner's gap in the curved row

The owner asked why the curved row had an empty slot at about 1900 px wide (Dec 20). The row adds a tile whenever the frame gets wide enough to need one, and a tile added mid-run started its loop from the moment it appeared, out of step with the rest. Two tiles then travelled on top of each other and left a slot empty. It showed after the window had been widened past one of those steps (about 1220, 1630 and 2030 px), so a fresh load at the same width looked fine.

The row now starts over, every tile in step, whenever the number of tiles changes, and each tile's photo is remembered per row size, so a restart can't repeat a photo.

Checked: loaded at 1900, 1440 and 1024 and watched for 40 s each; widened 1400 to 1900 and 1700 to 2300, and narrowed 1900 to 1400, mid-run; the widest bare stretch between photos stays the normal 10 to 16 px gutter, the photos run in order with no repeats, and the phone row shows its three tiles with the same gutters.

## Round 7 · the owner's server fix

The owner moved the fix to the server (Dec 20): AI decides what gives a place away and repaints those parts, so the photo now leaves the phone, and the owner asked for a consent screen that says so. The old lines ("The scan runs on your phone", "Only a test copy goes out", "never stored") were no longer true. A first pass named the AI provider; the owner asked for no provider names and a more professional tone.

- The consent step is titled "Your photo will be sent to our server". Its first two facts say that AI checks the photo on our server and edits anything that could reveal where you live, and that we delete it as soon as the fix is ready. The location and counts-only facts stay.
- The landing's privacy section is now "Fixed on our server, then deleted": nothing is sent until you agree; we delete it once the fix is ready and keep counts only; the guess stays hidden. "Never stored" is gone: "we delete it" speaks for our server only.
- The screens board's consent title matches.

Checked: the consent step at 1440 in light and dark and on a phone (all four facts and the 18+ box above the button); the privacy section at 1440 and on a phone; the screens board; `tsc` and the build pass; no console errors.

## Round 7 · the audit fixes

The owner approved fixing every finding of the whole-frontend audit (Dec 20).

- The fixed porch photo still read the small cross-street sign under the main one, and the two names give away the corner. It now shows another name, and it is a clue of its own ("Cross street", Text), outlined in the hero and the app and listed with its crop pair in the result.
- The fixed pass still showed the flight number and date, which look up the route. Both are swapped and form a clue ("Flight and date"), with its own highlighter strokes in "Every clue, found" and a box turned 13.5 degrees, flatter than the print, so it stays off the FLIGHT: label.
- "Checked again after the fix" rests at 30%, so the fixed pass is what shows; the two answers are labels in their photos' corners instead of tags beside the slider, which read as buttons.
- Privacy's body is the same 20 px as Limits (it was 28).
- Dark mode: the Swapped band and the desktop start's band turn to night indigo; they stayed electric blue.
- Phones: the start's heading sits on the grain band like the desktop's, and the samples are rows with what an AI reads in each, so the screen no longer leaves 300 px empty. The found photo is 340 px tall (it was 240), the clues sit in two columns by number, and the level picker and both buttons are in the bottom bar, so all of it shows on a 390 by 844 screen.
- Small: a share picture and card tags; the browser bar follows the theme; the hero's line ends in a full stop; the map credit names OpenStreetMap once; data in the file has a file icon instead of an empty ring that read as unticked; /check has one h1 (the step's title); the sample buttons are named by their visible words; two contrast misses on the screens board (4.4:1) now pass; footer links are 44 px tall to tap.
- A short desktop window (860 px or less) closes up the clue rows, so "Fix quietly" stays in view with the pass's six clues.

Checked: the top of the landing at 1900, 1440, 1024 and on a phone; the app's start, found (porch, pass, screenshot, Max), checking and result steps on a 390 by 844 phone in light and dark; the start and found steps at 768; the found step at 1024 × 768 through 1900 × 1000; the screens board's phones (nothing hidden under a bottom bar); axe finds nothing on the landing, /check and /screens at 1440 and 390, light and dark; `tsc` and the build pass; no console errors.

## Round 7 · the owner's note on the model caption

The owner asked to drop "Tested against Gemini 3.8 Flash" under the fixed side of "Checked again after the fix" (Dec 20): the site names no AI model or provider. In its place the fixed side's line mirrors the original's: "Name, route and barcode swapped" against "Name, route and barcode readable".

Checked: the section at 1440 and on a phone; no other page names a model or provider; `tsc` and the build pass; no console errors.

## Round 8 · the owner's accounts and screen security

The owner asked for more of the wireframe filled in (Dec 21): sign in and log in for saving photos, and a screenshot and recording block, with all the screens that go with them.

- Log in and Create an account, by emailed code with no password: the email, then six digits in two groups of three. A new email after log in gets one short "Create your account" step with the 18+ box. The pages are plain paper with one column (see the reviewer's fixes below).
- "Save to your account" on every result, as a quiet row under the lead. Logged out it opens the log in flow in a sheet and saves when it's done. Only the fixed copy is saved.
- Saved photos (a grid, each tile opening a sheet with Download, Share and Delete) and Settings (account, screen security, the default privacy level, theme, and deleting saved photos or the account, each behind a confirmation).
- The nav: "Log in" before "Fix a photo", or the avatar after it with Saved photos, Settings and Log out; on phones in the menu. The footer links to Saved photos and Settings. The landing's privacy section gains "Saving is up to you."
- Screen security. No web page can block a screenshot or a recording, or tell when one starts, so the web keeps the original off screen instead: with "Keep originals off screen" on, it shows only while "Hold to see original" is pressed, and the frame stays empty until then (the fixed copy stands in once there is one). Settings says plainly what the browser can't do. The planned phone apps could block screenshots on Android (`FLAG_SECURE`) and hide originals while an iPhone screen is recorded; the screens board shows that as a planned frame.
- Accounts are a preview until a server keeps them: nothing leaves the browser, no email is sent, any six digits work, and the pages say so.
- The consent step, its map credit and the server-edit option no longer name Google (the owner's rule: no AI or map provider names in the UI).
- Fixed on the way: a hidden original at the found step first showed the fixed copy under the clue outlines, which pointed at stand-ins as if they were the clues, so it is an empty frame now; the saved photo sheet's buttons collapsed to the height of their words on phones; the hold button sat inside an element with the image role, where screen readers can't reach it; a toast repeated the saved row's own confirmation.

Checked: every new screen at 1440 and on a 390 by 844 phone in light and dark (log in, code, create, the email error, saved photos empty, logged out and filled, the photo sheet, settings logged in and out, the avatar menu and the phone menu, screen security on the found, result, couldn't check and screenshot steps, holding, the save sheet and the saved row); the top of the landing at 1900, 1440, 1024 and on a phone, logged in and out; the screens board's new frames; axe on all of them finds nothing at 390, and at 1440 one moderate note while the avatar menu is open (Radix draws the menu outside the page's landmarks); `tsc` and the build pass; no console errors.

The reviewer passed the wording and the accent and asked for five fixes, all made:

- The empty frame before the fix read as broken or loading: a flat grey slot with outline boxes over nothing. The outlines and their numbers now wait until the original is held, and the frame's one thing is the hold control in its middle: an ink circle with an eye, "Hold to see original" under it. Both step away while held. The same control sits on the share prompt's original, on "Couldn't check" and on the device fixer before its fix. Over the fixed copy the corner label stays. A finger waits a beat before the original shows, so a scroll that starts on the frame shows nothing.
- Log in and Create an account no longer sit on the blue grain band with a centred white card, which looked like a template and outweighed the landing. They are plain paper now: one 400 px column, the heading and its line over the form, no card. The band stays the start screen's alone.
- Saved photos: every tile carried the same "Far off" label. The grid drops it; the sheet that opens a photo still shows it.
- The result's "File data" box looked like a disabled button. A clue in the file now gets a plain tile the size of one crop, with the file mark the clue list uses.
- "Second try, after the fix: far off. First try: your block." read backwards. It reads "First try: your block. After the fix: far off." now.

Checked: the found, scanning, couldn't check, screenshot result, share prompt and device fixer states with screen security on, held, by keyboard (the focus ring runs round the frame) and on a 390 by 844 phone, where the words wrap under the eye in the narrowest frame; log in, code, create and the email error at 1440 and 390 in light and dark; the saved grid; the result's crop list; the board's frames 13, 14, 17, 20 and 22. axe is clean on all of them except the avatar menu's known note; `tsc` and the build pass; no console errors.

## Round 9 · the wait and the result

The owner asked for the app's other screens to look better (Dec 22) and turned down a first try that left this design behind. This round stays inside it. The two screens that needed it most came first, because the wait is about a minute long and the result is what people came for. The owner took both as they are (Dec 22) and asked for the other screens the same way.

What was wrong, going through every screen with the kit's critique:

- The photo stood in a rounded frame while the AI worked, then jumped to the left edge and grew at the answer. Now it is there from the consent step on, and the headline keeps one height.
- The steps and the clues under them had the same round marks and the same weight, so they read as one list of seven. The steps are one bar with one line of words now.
- During the wait a clue was a number and a name, and at the end a row of a different kind. Now it is one list that fills in: a close-up of the original, and an empty frame that gets a tick and then the fixed close-up.
- The result's photo carried only the last answer, and an answer that wasn't good enough lost the slider. Both carry both answers now, and "Still shows" is drawn over both copies.
- On a phone a finger on the slider could not scroll the page, and there the photo is most of the screen.

An independent reviewer, given the pictures and the kit's rubric, asked for one layout from the wait to the answer (it was two), numbers that stay the same, larger corner labels on the desktop photo, the slider's handle on its line, both buttons in one row on a short window, and a headline that fits one line. All made.

Checked: every step and ending at 1280 × 660, 1360 × 800, 1440 × 790, 1900 × 1000, 820 × 1180, 390 × 844, 390 × 664, 375 × 553 and 320 × 568, light and dark; a landscape photo; the three samples; screen security on; ten clues at once, two and none; reduced motion; the slider by keyboard, by touch and by a tap; saving to the account; axe finds nothing in twelve states at 1360 and 390; the tests, `tsc` and the build pass; no console errors.

## Round 10 · the start and the account pages

The other screens the same way, shown to the owner today next to new (Dec 22). They took the start and turned down a new "Your photo will be sent to our server": named rows on hairlines, no icons, the 18+ box and both buttons in one row. "The old one is better", so that step stays as it was. The account pages keep their forms and cards for the same reason, and the photos do the work.

- Start: the samples are as wide as the drop card and cropped to what gives each one away, with that said under each name. The ride sample shows its driver and plate; it showed an empty map. "choose one" is underlined before it is hovered. At night the card is a lighter blue, since it vanished against the band, and dragging a photo over it and the focus ring show there too.
- Log in, Create an account, and saved photos with nothing to show: a fixed copy fills the left of the window. They were a narrow column on an empty page, and three pages with three layouts.
- Saved photos: larger, in their own shapes, without captions. An opened one takes the window, like the result; it was a small copy in a sheet, smaller than the photo's first showing. Focus returns to the photo that was open last.
- Settings: three groups instead of five, three of which held a single row, and pictures where there were only words.
- Camera (phones): the view fills the width under the header, where the photo stays in the next steps, with the bar of two buttons the other steps have. It was a rounded frame in the middle of the page. When the camera can't open, "Choose from your photos" is there; there was only "Go back".

An independent reviewer, given pictures of the start and the kit's rubric, asked for the lighter card at night, the underline, better crops and no hover effect on the samples. All made.

Checked: every account page logged in and out, with none, three and nine photos, an opened one, deleting, and the switch, at 1360 × 800, 1280 × 660, 820 × 1180, 390 × 844 and 360 × 640, light and dark; the start at the same sizes, with a photo dragged over it and a wrong file; the opened photo by keyboard and by touch; the save sheet; axe finds nothing in thirteen account states and on the start, at 1360 and 390, light and dark; the tests, `tsc` and the build pass; no console errors.

## Round 11 · one boarding pass instead of two

"Every clue, found" and "Checked again after the fix" showed the same boarding pass one after the other, each about 400 px wide in a page 1360 wide, the second between two captions that repeated its labels. They are one section now, laid out like the app's result: the pass runs to the window's left edge at twice the width, the clues are marked one by one with their names beside it, "Your town" stands for a moment, and the fixed copy glides in with "Far off". The page is about one laptop screen shorter and says it in fewer words. Nothing in it is new to the design: the highlighter, the slider, the corner labels and the photo at the window's edge were all the owner's picks. Shown to them as a picture and a film before it went in (Dec 22).

Checked: 1280 × 660, 1360 × 768, 1440 × 900, 1900 × 1000, 820 × 1180, 390 × 844, 360 × 640 and a phone held sideways; light and dark; the slider dragged while the clues are still being marked, by arrow keys, and after the window changes size; reduced motion; axe finds nothing; the tests, `tsc` and the build pass; no console errors.

## Round 12 · fewer words, and a bar that tells the truth

The owner tried the live app with a photo of their own (Dec 22): "the ui is too word heavy", and while it is fixing "it gets stuck on the first bar then jumps from 1 to 3".

- A photo without a score had a headline ("Fixed, but not scored"), a sentence that said it again, and a table of what was sent. The photo's corner already says "Not scored". The headline and the sentence are gone; what is left is the photo, the close-ups and the buttons, in the middle beside the photo, with the close-ups larger.
- The scored result repeated its two labels in a sentence. Gone too.
- "Swapped for an ordinary look-alike" stood under every part of the scene, beside the two pictures that show it. It is for screen readers only now, and the other lines name what is there instead: "A made-up number", not "Swapped for a made-up number".
- "What left this device" is one small line under the buttons. It opens a sheet with the same table, why there is no score, and the map credit.
- The clues are numbered without gaps: a clue the fix left alone isn't in the answer, and a list that went from 1 to 3 looked like something was missing.
- The bar stood still for half a minute and then skipped a step, because the running part stopped at 88%, and because the progress most likely reached the app together with the answer: our server's host promises to pass events on as they come, and may hold anything else back. Each part now goes by the clock and by what the server says, whichever is further; the server sends its progress as events; and lines that still come together are shown one after the other.
- The porch sample said "Attacking the fixed photo again" while its clues were still being swapped. The server said so when it was recorded and has since been put right, so that early line is out of the recording.

On a phone the privacy level was out of sight on the step before a photo is sent: the bar at the bottom, with the 18+ box in it, covered it on any window shorter than about 760 px. The owner: "I cant see the effort level bar as its hidden under the 18 or older asking, fix that by removing the 18 or older ask". The level has the box's place in the bar now, so it is in view whatever the window's height, and "For ages 18 and over" is a small line under the buttons. The rest of that step is as it was.

Checked with a stand-in server, light and dark: the wait with steps that arrive one by one, all at once, with a second round, and from the older server (always 1, 2, 3, and the bar never stands still); the answers at 1280 × 660, 1440 × 790 and 1888 × 918 with the main button in view; the privacy level seen and pressed on eight window sizes from 320 × 568 to 1440 × 790; the sheet by keyboard, with the focus back on its button; axe on the changed screens, nothing found. Not tried on a real phone, or against the live server.

## Round 13 · the view in one line

Normal keeps the view now (hills, trees, a house), and the list said so once for each part: three or four rows with "Kept: part of the view".

- They are one row, "View, Kept", with the largest part as its close-up. A view with parts of one kind has that kind's name ("Trees or plants").
- The row is there during the wait as well. It has no empty frame, so nobody waits for it to change, and the bar counts only what will be swapped.
- A sign in front of trees could end up with the trees' number and close-up in the answer, because the answer's clues were matched to the first ones by place alone. They are matched by kind first now, then by how well the boxes agree (`lib/listed.ts`).
- Where every clue had to stay, the headline said "We found nothing to swap" above a row that said a sign still gives a clue. It is "What we left in can still give the place away" now; the old one is for a photo without a clue.

Checked with a stand-in server: the wait and the four answers with a kept view at 1280 × 660, 1440 × 790, 390 × 844 and 360 × 640, light and dark, with the main button in view. Not tried on a real phone, or against the live server.

## Round 14 · a front page that reads at once

The owner on the 3D front page that waited for a yes (Dec 26): "the new version will just be hard for judges to understand. I think we stick with the old one and unslop it". So the 3D page stays off, and the page that was live was cut down. The app's own screens are as they were.

- The first screen is the headline on flat navy beside the porch, with a line between "Before" and "After" that crosses the photo once and that anyone can drag. The drawn sunset, the light behind it and the pieces that came in one after the other are gone.
- "You be the AI" is played by tapping what gives the photo away. Under the dark street with a round light nobody knew what to do. At the end the made-up names go in while the photo is still in view.
- One "How it works" with four pictures of one street sign replaces three sections: the close-ups with a lens, the table with a dot for every request, and the pass marked clue by clue. The pass is still in the row of photos and in the app.
- The two tilted phones are gone, and "Screenshots" with them from the menu. The app still has the ride sample.
- The results say what they mean in one sentence; the rules, the ranges and the second try open under "How we tested".
- Privacy and limits are short lists. The page ends on a photograph of an evening. The privacy level and the name across the whole width are gone from there.
- Everything to read is there when its part of the page comes in: nothing fades in on the way.
- The street sign in the row of photos had two real street names on it. They are made-up ones now, like the names in the other photos we changed, and the credits say so.

Checked: seven window sizes from 320 × 568 to 1920 × 1080, light and dark, every scroll position; the game played through with a mouse and a finger; reduced motion; larger letters; the tests with mouse, finger and keyboard. Not tried on a real phone.
