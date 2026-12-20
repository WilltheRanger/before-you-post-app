# Hierarchy map and component manifest

ui-director Steps 3–4. Written before the critique round so the judges get the same map the build used.

## Hierarchy map

### Landing (`#/`) · mode: Persuade · spectacle budget 1 of 3 used

| Section | L1 | L2 | L3 / L4 | Spectacle |
|---|---|---|---|---|
| Nav (floating frosted bar) | | "Fix a photo" (filled, accent) | Comma logo + wordmark, 4 text links (L4) | none |
| Hero | "Post the photo, not your address" + "Fix a photo" | Sub-line; "Try this photo" text link; the porch photo card with its loop (found, the fix wipes in, far off) | Dusk band with light grain behind the card | **the hero loop** |
| The curved row | | "A photo can say where you live" + one line, above the photos | Ten Unsplash photos round a cylinder (TiltedGridHero), decoration, in a plain section under the hero | **the row** |
| Believable stand-ins (raised panel) | | Heading + 1 sentence | Street sign and house number crops, original → fixed; a lens follows the mouse over each crop (MagnifierLens) | none |
| Swapped, not blurred (grain band, full width) | | Heading + 1 sentence, in light words | Two phones in real CSS 3D (Phone3D) with the drawn ride screenshot, facing each other (the original turned right, the fixed one left), labelled under each | none |
| Every clue, found (raised panel) | | Heading + 1 sentence | Scan loop on the boarding pass: yellow highlighter strokes, one ink sweep, the verdict label in the top left corner; a plain list beside it (xl) | **the scan loop** |
| Checked again after the fix (blue tint) | | Heading + 1 sentence | The fixed pass + before/after chips, one ink sweep | none |
| Privacy (navy band) | | Heading | Three facts, icon + title + one sentence | none |
| Limits | | Heading | Accordion, 4 plain limits | none |
| Closing (raised block) | | Heading + "Fix a photo" | Privacy level pill (Normal, Strong, Max) beside the button | none |
| Footer (navy) | | | One line, OSM credit, sample and row photo credits, links, Light/Dark switch (L4); the name set as wide as the page at the bottom, fading into the navy (decoration) | none |

### Check (`#/check`) · mode: Operate · spectacle budget 0

| Step | L1 | L2 | L3 / L4 |
|---|---|---|---|
| Start | "Fix a photo before you post it". Desktop: one centred column on the grain band (heading and line in light words, the 760 px drop card straddling the band's 6 degree edge, 640 px samples on paper below), the drop area being also the button that opens the picker (PhotoDrop); no "Take a photo" and no separate "Choose" button (owner, Dec 20). Phones: "Take a photo" | Phones: "Choose from your photos" | Three sample tiles |
| Consent | "Before anything leaves your phone" + "Agree and check" (disabled until 18+) | "Not now" | Four plain facts, 18+ checkbox |
| Checking | The photo with outlines appearing + verdict label ("Checking") | Named steps list | |
| Found | Band headline ("This photo shows your block") + "Fix quietly" ("Fix with Max" at Max) | Photo with numbered outlines, chip; privacy level pill | Clues grouped by kind (type only); Max's one-line warning |
| Fixing | Photo with change outlines + chip ("Fixing quietly", or "Fixing with Max") | Named steps | |
| Result | "The AI missed" + "Share fixed photo" | Compare slider, before/after bands | Show changes, What changed, OSM credit, "Share original anyway" |
| Miss | "We can't hide this one quietly" + "Try the deep fix" | Band proof | One plain sentence |

Micro-interactions only on Check: press scale 0.98, focus rings, the verdict label's letter roll when its band changes, the typing dots while a step runs.

## Component manifest

Sourcing note: the kit wants 21st.dev first, then shadcn/Magic UI. When this was built, the 21st.dev MCP was not connected, `API_KEY_21ST` was not set, and 21st.dev, ui.shadcn.com and magicui.design were blocked by the network policy (see `21st-board.md`). The owner opened those three hosts on Dec 20, after the build. So primitives come straight from the npm packages shadcn itself wraps (Radix, Vaul, Sonner) with thin token-styled wrappers, and product-specific parts are hand-built because they are the product itself.

| Component | Level | Source | Fit test (job · level · mode · competition · removal) | Asset |
|---|---|---|---|---|
| `Button` (`ui/button.tsx`) | L1/L2 | shadcn Button pattern: cva + Radix `Slot` | Primary/secondary actions · weight by variant · both modes · one filled button per view · needed | none |
| `Checkbox` | L3 | Radix Checkbox | 18+ confirmation · quiet · Operate · no · needed by plan | none |
| `Switch` | L3 | Radix Switch | "Show changes" · quiet · both · no · needed: the fix looks invisible without it | none |
| `Accordion` | L3 | Radix Accordion | Limits, What changed · quiet · Read/Operate · no · needed (honesty section) | none |
| `ResponsiveSheet` | L2 | Radix Dialog (≥768px) / Vaul Drawer (phones) | "Share the original?" prompt · modal · Operate · no · needed (safety prompt) | none |
| `Toaster` | L4 | Sonner | Share confirmation · quiet · Operate · no · needed | none |
| Mobile menu | L4 | Radix Dialog | Nav links on phones · quiet · Persuade · no · needed | none |
| `SiteNav`, `SiteFooter` | L4 | Hand-built; round 4 nav is a floating frosted-glass bar | Navigation · quiet · Persuade · no · needed | Comma logo (`brand/logo.tsx`, from the logo set) |
| `Hero` + `HeroPhoto` | L1/L2 | Hand-built (round 4): one photo card with the product loop on it, a clip-path dusk band with grain behind | The promise + the product · L1 copy, L2 photo · Persuade · photo right, text left · needed | `porch.webp`, `porch-fixed.webp` |
| `PhotoSlot`, `ClueOutline` | L2 | Hand-built; PhotoSlot takes an optional `view` (a crop in photo pixels) | The photo and what gives it away · Operate · no · core | Sample photos or the drawn screenshot, see `assets.md` |
| `ScanLoop` | L2 | Hand-built, modelled on Signal's encryption panel; round 5 swaps the numbered boxes for highlighter strokes (SVG masks along each line, multiply blend) | Shows the attack in one look · Persuade · in its own section · strongest "how it works" | `pass.webp`, cropped closer with PhotoSlot's `view` |
| `CompareSlider`, `CompareCaptions` | L1 on Result | Radix Slider for the handle (keyboard, screen reader) + hand layout; captions under the photo | Proof nothing looks edited · Operate/Persuade · no · core | Original and fixed photos |
| `RideScreen`, `ScreenShot` | L2 | Hand-built: a ride app screen drawn at 390 × 844, scaled into slots | The screenshot sample · both · no · needed | Drawn in code |
| `VerdictChip` + `RollText` | L1 detail | Hand-built (signature) | Names the band · a flat tinted label flush in the photo's corner (`corner` tl, bl, br or b; outer radius xl or 2xl), plain rounded off a photo; no pill, dot or shadow; exactly two sizes, `hero` (15px, the landing's photos) and `app` (13px, the app at every width) · both · no · core | none |
| `Findings`, `StepList` | L3 | Hand-built lists | Clue types grouped; named steps · Operate · no · core | none |
| Icons | L4 | Lucide (one set, 1.5–1.75 stroke) | Facts, status bar, close/back · quiet · no · needed | Lucide, ISC |
| `TiltedGridHero` (`ui/tilted-grid-hero.tsx`) | L2 | 21st.dev, the owner's pick (Dec 20), copied as given minus "use client"; fixed reduced motion, which used to stack every tile in the middle | Why it matters, in pictures · decoration (aria-hidden) · Persuade · its own section, words above it · the page's only moving row | Ten Unsplash photos, see `assets.md` |
| `MagnifierLens` (`ui/magnifier-lens.tsx`) | L3 | Modelled on 21st.dev's MagnifierLens (baozhouqi), the owner's pick (Dec 20), rebuilt without an animation library | Lets anyone look for seams in the stand-in crops · decoration (aria-hidden lens; the picture keeps its alt) · Persuade · mouse and pen only, touch keeps scrolling; it is the cursor while it shows · fades in under 200ms, off under reduced motion | The crops themselves |
| `PhotoDrop` (`product/photo-drop.tsx`) | L1 | Modelled on 21st.dev's File Dropzone (joyco), the owner's pick (Dec 20); a label round a native file input | The desktop start screen's one way in besides the samples: a modest white card (560 wide) with the hairline and the card shadow, "Drop a photo here or choose one" with "choose one" in the link blue, and "JPEG, HEIC or PNG" · Tab, Enter and Space through the native input, focus ring on the card · Operate · lights up in brand blue while a file is dragged anywhere over the page; one line for a file that isn't a photo or is over 40 MB; a photo moves on to the consent step · phones keep "Take a photo" | none |
| Footer name (`SiteFooter`) | L4 | Modelled on 21st.dev's wordmark footer (vilqor), the owner's pick (Dec 20), without its status line | The page ends on the name · decoration (aria-hidden; the nav says the name) · Persuade · sized to the page with container units (`100cqw / 7.01`), white at 20% fading to nothing | none |
| `PrivacyLevel` (`product/privacy-level.tsx`) | L2 | Hand-built from the owner's pick on the animation board: chatcn's reasoning-effort pill (21st.dev); round 5 makes the knob draggable with hand-rolled springs and detents (no animation library) | Normal, Strong, Max, names only · a radio group with roving focus, plus drag · Operate (app), Persuade (closing band) · beside the main action · needed by the plan's Max mode | none |
| Font | all | Inter Variable via `@fontsource-variable/inter` | Signal's family; calm, technical | Inter, OFL |
