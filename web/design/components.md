# Hierarchy map and component manifest

ui-director Steps 3–4. Written before the critique round so the judges get the same map the build used.

## Hierarchy map

### Landing (`#/`) · mode: Persuade · spectacle budget 1 of 3 used

| Section | L1 | L2 | L3 / L4 | Spectacle |
|---|---|---|---|---|
| Nav | | "Check a photo" (filled, accent) | Wordmark, 4 text links (L4) | none |
| Hero (pale blue block) | "Post the photo, not your address" + white "Check a photo" button | Subhead; "or try a sample photo" link; two phones: before (found your block) and after (far off) | Phone chrome | none: phones are static |
| Intro | | "Why check before you post?" | One sentence | none |
| See it the way an AI does (violet panel) | | Heading + 1 sentence | Scan panel: photo, clue outlines, findings card | **Slot 1 of 1: scan to verdict loop** |
| Believable stand-ins (cyan) | | Heading + 1 sentence | Compare slider + "Show changes" switch (interactive, not a showpiece) | none |
| Checked again after the fix (blue) | | Heading + 1 sentence | Two band dials (before, after) + one caption | none |
| Swapped, not blurred (violet) | | Heading + 1 sentence | Original/fixed screenshot pair | none |
| Privacy (raised band) | | Heading | Three facts, icon + title + one sentence | none |
| Limits | | Heading | Accordion, 4 plain limits | none |
| Closing (cyan block) | | Heading + white "Check a photo" | | none |
| Footer (navy) | | | Name, one line, OSM credit, links, theme switch (L4) | none |

### Check (`#/check`) · mode: Operate · spectacle budget 0

| Step | L1 | L2 | L3 / L4 |
|---|---|---|---|
| Start | "Check a photo before you post it" + "Take a photo" | "Choose from your photos"; drop zone (desktop) | Three sample tiles |
| Consent | "Before anything leaves your phone" + "Agree and check" (disabled until 18+) | "Not now" | Four plain facts, 18+ checkbox |
| Checking | The photo with outlines appearing + verdict chip ("Checking") | Named steps list | |
| Found | Band headline ("This photo shows your block") + "Fix quietly" | Photo with numbered outlines, chip | Clues grouped by kind (type only) |
| Fixing | Photo with change outlines + chip ("Fixing quietly") | Named steps | |
| Result | "The AI missed" + "Share fixed photo" | Compare slider, before/after bands | Show changes, What changed, OSM credit, "Share original anyway" |
| Miss | "We can't hide this one quietly" + "Try the deep fix" | Band proof | One plain sentence |

Micro-interactions only on Check: press scale 0.98, focus rings, the chip's letter roll when its band changes, the typing dots while a step runs.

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
| `Hero` + `HeroPhoto` | L1/L2 | Hand-built (round 4): one photo card with the product loop on it, a clip-path gradient band behind | The promise + the product · L1 copy, L2 photo · Persuade · photo right, text left · needed | `porch.webp`, `porch-fixed.webp` |
| `PhotoSlot`, `ClueOutline` | L2 | Hand-built | The photo and what gives it away · Operate · no · core | Sample photos or the drawn screenshot, see `assets.md` |
| `ScanLoop` | L2 | Hand-built, modelled on Signal's encryption panel | Shows the attack in one look · Persuade · in its own section · strongest "how it works" | `pass.webp` |
| `CompareSlider`, `CompareCaptions` | L1 on Result | Radix Slider for the handle (keyboard, screen reader) + hand layout; captions under the photo | Proof nothing looks edited · Operate/Persuade · no · core | Original and fixed photos |
| `RideScreen`, `ScreenShot` | L2 | Hand-built: a ride app screen drawn at 390 × 844, scaled into slots | The screenshot sample · both · no · needed | Drawn in code |
| `VerdictChip` + `RollText` | L1 detail | Hand-built (signature) | Names the band · solid pill · both · no · core | none |
| `BandMark`, `BandDial` | L2 | Hand-built SVG (signature) | Three rings: block, town, far off; no guess, no distance · both · no · core | none |
| `Findings`, `StepList` | L3 | Hand-built lists | Clue types grouped; named steps · Operate · no · core | none |
| Icons | L4 | Lucide (one set, 1.5–1.75 stroke) | Facts, status bar, close/back · quiet · no · needed | Lucide, ISC |
| Font | all | Inter Variable via `@fontsource-variable/inter` | Signal's family; calm, technical | Inter, OFL |
