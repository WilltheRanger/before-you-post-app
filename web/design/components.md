# Hierarchy map and component manifest

ui-director Steps 3–4. Written before the critique round so the judges get the same map the build used.

## Hierarchy map

### Landing (`#/`) · mode: Persuade · spectacle budget 1 of 3 used

| Section | L1 | L2 | L3 / L4 | Spectacle |
|---|---|---|---|---|
| Nav (floating frosted bar) | | "Fix a photo" (filled, accent) | Comma logo + wordmark, 4 text links (L4) | none |
| Hero | "Post the photo, not your address" + "Fix a photo" | Sub-line; "Try this photo" text link; the porch photo card with its loop (found, the fix wipes in, far off) | A dusk sky across the whole top of the page, behind the nav and the words (white on blue), down to an orange horizon along one edge rising 6 degrees; the photo breaks out over the edge | **the hero loop** |
| The curved row | | "A photo can say where you live" + one line, above the photos | Ten Unsplash photos round a cylinder (TiltedGridHero), decoration, in a plain section under the hero | **the row** |
| Believable stand-ins (raised panel) | | Heading + 1 sentence | Street sign and house number crops, original → fixed; a lens follows the mouse over each crop (MagnifierLens) | none |
| Swapped, not blurred (grain band, full width) | | Heading + 1 sentence, in light words | Two phones in real CSS 3D (Phone3D) with the drawn ride screenshot, facing each other (the original turned right, the fixed one left), labelled under each | none |
| Every clue, found (raised panel) | | Heading + 1 sentence | Scan loop on the boarding pass: yellow highlighter strokes, one ink sweep, the verdict label in the top left corner; a plain list beside it (xl) | **the scan loop** |
| Checked again after the fix | | Heading + 1 sentence | The pass in a before-and-after slider, resting at 30% so the fixed pass shows; each answer is a label in its photo's corner (top left on the original, bottom right on the fixed), with a caption and a line beside each side | none |
| Privacy | | Heading | Three sentences set large, the claim in ink and the rest in grey; no icons | none |
| Limits | | Heading + one line | Four plain limits in a two by two grid, each under a dark rule, all open | none |
| Closing and footer (the hero's dusk, turned over) | | "Fix your next photo before it goes out" + "Fix a photo" | Privacy level pill (Normal, Strong, Max) beside the button, on a sky that starts at a 6 degree edge with the horizon's glow and darkens to navy. Below it: links, Light/Dark switch, OSM credit, sample and row photo credits (L4); the name set as wide as the page at the bottom, fading into the navy (decoration) | none |

### Check (`#/check`) · mode: Operate · spectacle budget 0

| Step | L1 | L2 | L3 / L4 |
|---|---|---|---|
| Start | "Fix a photo before you post it" (the page's h1). Desktop: one centred column on the grain band (heading and line in light words, the 760 px drop card straddling the band's 6 degree edge, 640 px samples on paper below), the drop area being also the button that opens the picker (PhotoDrop); no "Take a photo" and no separate "Choose" button (owner, Dec 20). Phones: the heading at the foot of the same grain band, which takes the room the samples and buttons leave (audit, Dec 20); "Take a photo" | Phones: "Choose from your photos" | Three samples: tiles on desktop, rows on phones (thumbnail, name, what an AI reads in it) |
| Consent (their own photo) | "Your photo will be sent to our server" + "Agree and fix" (disabled until 18+) | "Not now" | Four plain facts (what the copy leaves out; AI services see and edit it; whether it can get a score, and what that needs; we discard it), 18+ checkbox, the privacy level. No provider names (owner). A sample skips this step: it sends nothing |
| Fixing your photo (their own) | The photo with a numbered outline for each clue the server finds, which turns blue once it is swapped + label ("Checking", then "Fixing quietly") | Three named steps | The same clues in a list, each marked when it changes |
| Checking (samples) | "Checking a sample photo" + the photo with outlines appearing + verdict label ("Checking") | "The photo is made up and its answers are prepared, so nothing is sent"; named steps list | |
| Found (samples) | Band headline ("This photo shows your block") + "Fix quietly" | Photo with numbered outlines, chip | Clues grouped by kind (type only), in two columns by number on phones; data in the file marked with a small file icon. No privacy level: a sample has one fixed picture, which no level would change |
| Fixing (samples) | Photo with change outlines + chip ("Fixing quietly") | Named steps | |
| Result | "The AI missed" + "Share fixed photo" (a sample: "Fix your own photo") | The photo edge to edge as a compare slider, the after label in its corner: the left of the screen on desktop, the full width above the words on phones | Both tries in one line, in order ("First try: your block. After the fix: far off."); each clue as a before and after crop pair, a clue in the file as one plain tile with the file mark; OSM credit; "Choose another photo". A computer saves the copy instead of sharing it. A sample adds "These answers were prepared, not checked live." to the line and has no save row and no OSM credit; its second button is "Try another sample", which plays the next one |
| Fixed, not scored | "Fixed, but not scored" + "Share fixed photo" | The same slider with the "Not scored" label | One or two sentences: an AI found nothing left to search for, and why there is no score (taken somewhere else, or its scores for the week are used up); the crop pairs; "Choose another photo" |
| Still shows | "It still gives your town away" + "Try Strong" (after Strong, "Try Max") | The fixed photo, edge to edge, with "Still shows" outlines on what was kept and what the last attack found as the label | What was swapped, what still shows and that the next level changes more of the photo; a quiet "Save this copy anyway" row ("Share" on a phone); the crop pairs, kept clues first; "Choose another photo" |
| Can't hide (after Max) | "We can't hide this one quietly" + "Choose another photo" | The same photo and label | The same, with one sentence on why painting out the rest would show |
| Couldn't check | "We couldn't check this one" + "Try again" | The original photo, edge to edge, with the "Couldn't check" label | What went wrong, and that it never counts as a pass; "Choose another photo" |
| Share prompt (planned for the phone app, on the screens board only) | "Which one goes out?" + "Share fixed photo" | The fixed photo and the original side by side, the fixed one first with a blue ring, each with its label | "Share original anyway" |

On phones a step's two buttons share a row, the main one on the right, and on a short window (the browser's bars showing) the photo gives up size, so the headline and its reason always show without scrolling: checked at 375 by 553 and 390 by 664.

Micro-interactions only on Check: press scale 0.98, focus rings, the verdict label's letter roll when its band changes, the typing dots while a step runs.

With screen security on (Settings), every step above keeps the original off screen until "Hold to see original" is pressed: Checking, Found and Couldn't check show the empty frame with no outlines and the hold control in its middle, the result shows the fixed copy alone (no slider) and its crops one per clue, and the share prompt's original side stays empty, with the same control.

### Accounts (`#/login`, `#/signup`, `#/photos`, `#/settings`) · mode: Operate · spectacle budget 0

| Screen | L1 | L2 | L3 / L4 |
|---|---|---|---|
| Log in | "Log in" + "Email me a code" | The email field, on plain paper under the heading and its line, no card | "New here? Create an account"; Close back home |
| Check your email | "Check your email" + "Log in" (disabled until six digits; the sixth submits) | Six digit boxes in two groups of three | "This preview sends no email. Any six digits work."; "Use another email", "Send a new code"; a wrong code says so under the boxes |
| Create your account / Create an account | The title + "Create account" / "Email me a code" (disabled until 18+) | The 18+ box | What an account keeps, in one plain paragraph; "Have an account? Log in" |
| Save to your account (from a result) | The result stays L1 | A quiet "Save to your account" row under the lead; logged out it opens the log in flow in a sheet titled "Log in to save this photo" | "Saved to your account" + View once saved |
| Saved photos | "Saved photos" | The grid of fixed copies, with no label on the pictures (the sheet shows it) | Name and date under each; the preview line; empty states for logged out ("Log in to see your saved photos") and for none yet ("Fix a photo") |
| A saved photo (sheet) | The photo + "Download" | "Share" where the device can share files | "Delete from your account", which asks first |
| Settings | "Settings" | The groups: Account, Screen security, Fixing, Appearance, Delete | The note under screen security that browsers can't block screenshots; the preview line |

The site's nav has three parts: the name, the page's sections in the middle, and on the right what you can do. Logged out, "Log in" is an outlined button beside "Fix a photo", never one more section link (the owner, Dec 22); logged in, an avatar (the email's first letter) follows "Fix a photo", with Saved photos, Settings and Log out in its menu. A phone's menu ends on the same pair of buttons, under the page's sections and Settings.

## Component manifest

Sourcing note: the kit wants 21st.dev first, then shadcn/Magic UI. When this was built, the 21st.dev MCP was not connected, `API_KEY_21ST` was not set, and 21st.dev, ui.shadcn.com and magicui.design were blocked by the network policy (see `21st-board.md`). The owner opened those three hosts on Dec 20, after the build. So primitives come straight from the npm packages shadcn itself wraps (Radix, Vaul, Sonner) with thin token-styled wrappers, and product-specific parts are hand-built because they are the product itself.

| Component | Level | Source | Fit test (job · level · mode · competition · removal) | Asset |
|---|---|---|---|---|
| `Button` (`ui/button.tsx`) | L1/L2 | shadcn Button pattern: cva + Radix `Slot` | Primary/secondary actions · weight by variant · both modes · one filled button per view · needed | none |
| `Checkbox` | L3 | Radix Checkbox | 18+ confirmation · quiet · Operate · no · needed by plan | none |
| `ResponsiveSheet` | L2 | Radix Dialog (≥768px) / Vaul Drawer (phones) | "Which one goes out?" prompt, 600 wide on desktop and scrolling inside on a short window · modal · Operate · no · needed (safety prompt) | none |
| `Toaster` | L4 | Sonner | Short messages, such as which file to look for after saving; above a phone's button bar, never on it · quiet · Operate · no · needed | none |
| Mobile menu | L4 | Radix Dialog | Nav links on phones · quiet · Persuade · no · needed | none |
| `SiteNav`, `SiteFooter` | L4 | Hand-built; round 4 nav is a floating frosted-glass bar; round 6 footer opens with the closing on the dusk sky turned over | Navigation · quiet · Persuade · no · needed | Comma logo (`brand/logo.tsx`, from the logo set) |
| `Hero` + `HeroPhoto` | L1/L2 | Hand-built (round 6, option A "Dusk horizon", the owner's pick): one photo card with the product loop on it, breaking out over the lower edge of a full-width dusk sky with grain; the edge and the colour stops are measured from the words and the photo at every width (`useSky`) | The promise + the product · L1 copy, L2 photo · Persuade · photo right, text left · needed | `porch.webp`, `porch-fixed.webp` |
| `PhotoSlot`, `ClueOutline` | L2 | Hand-built; PhotoSlot takes an optional `view` (a crop in photo pixels, on a photo or the drawn screenshot) | The photo and what gives it away · Operate · no · core | Sample photos or the drawn screenshot, see `assets.md` |
| `ScanLoop` | L2 | Hand-built, modelled on Signal's encryption panel; round 5 swaps the numbered boxes for highlighter strokes (SVG masks along each line, multiply blend) | Shows the attack in one look · Persuade · in its own section · strongest "how it works" | `pass.webp`, cropped closer with PhotoSlot's `view` |
| `CompareSlider` | L1 on Result | Radix Slider for the handle (keyboard, screen reader) + hand layout; `before` and `after` draw inside each photo, so a corner label stays with its side | Proof nothing looks edited · Operate/Persuade · no · core; leans once when it comes into view, so it reads as something to drag | Original and fixed photos |
| `Bleed`, `CropPair`, `CropList` (`product/flow.tsx`) | L1/L3 | Hand-built (round 6, option C "Full bleed", the owner's pick) | The endings: the photo edge to edge with the words beside it; each clue as a before and after pair of crops cut from the two photos with PhotoSlot's `view` · Operate · no · core | The sample photos and the drawn screenshot |
| `Receipt` (`product/receipt.tsx`) | L3 | Hand-built definition list; its words come from `receipt()` in `lib/outcome.ts` | What left this device, what stayed and what our server keeps, under the answer for the person's own photo · quiet · Operate · no · needed (the consent step says what will happen, this says what did) | none |
| `WhichOneGoesOut` (`product/flow.tsx`) | L2 | Hand-built | The share prompt's choice: the fixed photo and the original side by side with their labels, one button under each · Operate · no · needed (safety prompt) | The sample photos and the drawn screenshot |
| `RideScreen`, `ScreenShot` | L2 | Hand-built: a ride app screen drawn at 390 × 844, scaled into slots | The screenshot sample · both · no · needed | Drawn in code |
| `VerdictChip` + `RollText` | L1 detail | Hand-built (signature) | Names the band · a flat solid label in the dusk's colours (indigo, orange, red), flush in the photo's corner (`corner` tl, bl, br or b; outer radius xl or 2xl, or none on an edge-to-edge photo, where only the inner corner rounds), plain rounded off a photo; no pill, dot or shadow; exactly two sizes, `hero` (15px, the landing's photos) and `app` (13px, the app at every width) · both · no · core | none |
| `Findings`, `StepList` | L3 | Hand-built lists | Clue types grouped (one heading level under the step's title); on phones two columns by number with no group names; data in the file gets a file icon in the number's place; named steps · Operate · no · core | none |
| Icons | L4 | Lucide (one set, 1.5–1.75 stroke) | Facts, status bar, close/back · quiet · no · needed | Lucide, ISC |
| `TiltedGridHero` (`ui/tilted-grid-hero.tsx`) | L2 | 21st.dev, the owner's pick (Dec 20), copied as given minus "use client"; fixed reduced motion, which used to stack every tile in the middle, and a tile added mid-run when the frame widened, which ran out of step and left a slot empty (the row now restarts in step) | Why it matters, in pictures · decoration (aria-hidden) · Persuade · its own section, words above it · the page's only moving row | Ten Unsplash photos, see `assets.md` |
| `MagnifierLens` (`ui/magnifier-lens.tsx`) | L3 | Modelled on 21st.dev's MagnifierLens (baozhouqi), the owner's pick (Dec 20), rebuilt without an animation library | Lets anyone look for seams in the stand-in crops · decoration (aria-hidden lens; the picture keeps its alt) · Persuade · mouse and pen only, touch keeps scrolling; it is the cursor while it shows · fades in under 200ms, off under reduced motion | The crops themselves |
| `PhotoDrop` (`product/photo-drop.tsx`) | L1 | Modelled on 21st.dev's File Dropzone (joyco), the owner's pick (Dec 20); a label round a native file input | The desktop start screen's one way in besides the samples: a modest white card (560 wide) with the hairline and the card shadow, "Drop a photo here or choose one" with "choose one" in the link blue, and "JPEG, HEIC or PNG" · Tab, Enter and Space through the native input, focus ring on the card · Operate · lights up in brand blue while a file is dragged anywhere over the page; one line for a file that isn't a photo or is over 40 MB; a photo moves on to the consent step · phones keep "Take a photo" | none |
| Footer name (`SiteFooter`) | L4 | Modelled on 21st.dev's wordmark footer (vilqor), the owner's pick (Dec 20), without its status line | The page ends on the name · decoration (aria-hidden; the nav says the name) · Persuade · sized to the page with container units (`100cqw / 7.01`), white at 20% fading to nothing | none |
| `PrivacyLevel` (`product/privacy-level.tsx`) | L2 | Hand-built from the owner's pick on the animation board: chatcn's reasoning-effort pill (21st.dev); round 5 makes the knob draggable with hand-rolled springs and detents (no animation library) | Normal, Strong, Max, names only · a radio group with roving focus, plus drag · Operate (app), Persuade (the closing, on the dusk) · beside the main action · needed by the plan's Max mode | none |
| `Input` (`ui/input.tsx`) | L2 | shadcn Input pattern, token-styled: 48 tall, hairline ring, brand focus ring, a red ring when `aria-invalid` | Email field · Operate · no · needed | none |
| `CodeInput` (`ui/code-input.tsx`) | L1 on its step | `input-otp` (MIT, no dependencies), the library shadcn's InputOTP wraps; one real input, so paste, autofill from a text and screen readers work | The six-digit code, in two groups of three · Operate · no · needed | none |
| `Confirm` (`ui/confirm.tsx`) | L2 | Radix AlertDialog | Every delete asks first; bottom-anchored on phones, a 400 wide dialog from 768 · Operate · no · needed | none |
| `AccountMenu` (`account/account-menu.tsx`) | L4 | Radix DropdownMenu | An outlined "Log in" button, or the avatar and its menu (Saved photos, Settings, Log out) · quiet · both · no · needed | none |
| `AppHeader` (`account/app-header.tsx`) | L4 | Hand-built, the check page's header | Wordmark home and the page's own controls, with a hairline under it · quiet · Operate · no · needed | Comma logo |
| `AuthLayout` + `useAuthFlow` (`account/auth.tsx`) | L1 | Hand-built | The email, code and finish steps, shared by the pages and the save sheet · Operate · no · needed | none |
| `SaveToAccount` (`account/save-to-account.tsx`) | L3 | Hand-built | Opt-in saving of the fixed copy from a result · quiet row, not a third button · Operate · no · needed | none |
| `SavedScreen`, `SavedViewer`, `SavedPicture` (`account/saved.tsx`) | L1/L2 | Hand-built grid; the viewer is a `ResponsiveSheet` | The saved fixed copies, with Download, Share and Delete · Operate · no · needed | The sample photos, or the user's own fixed copy kept in the browser (IndexedDB) while accounts are a preview |
| `SettingsScreen` (`account/settings.tsx`) | L1/L2 | Hand-built groups of rows; Radix Switch, RadioGroup and the PrivacyLevel pill | Account, screen security, the default privacy level, theme, delete · Operate · no · needed | none |
| `GuardProvider`, `HoldToSee` (`product/guard.tsx`) | L3 | Hand-built | Screen security: keeps originals off screen until held; in the middle of an empty frame, or flush in the corner over the fixed copy; lets go on blur and when the page is hidden · Operate · no · needed | none |
| Font | all | Inter Variable via `@fontsource-variable/inter` | Signal's family; calm, technical | Inter, OFL |
