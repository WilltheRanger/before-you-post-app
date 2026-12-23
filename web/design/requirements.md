# Requirements

Stage 2, uxui-workflow phase 1. Taken from the team's plan ("Before You Post: ForgeHacks build plan") and design doc, not from a new interview.

## Product

A web app for phones that checks a photo the way a stalker's AI would, quietly fixes what gives a place away, then attacks the fixed photo again. Built during ForgeHacks 2026 (Dec 20 to 26), AI and Cybersecurity track.

## Rules the screens must keep

1. Never show where the AI thinks the photo was taken, never a distance, never a map pin, and never the AI's own words.
2. Show only each clue's type and outline, and one of three bands, in words: found your block, found your town, far off.
3. A consent screen comes before any photo leaves the phone. It says plainly that the photo is sent to our server, where AI does the checking and the fixing, and that the app is for ages 18 and over. It names no AI provider (owner, Dec 20).
4. Fixes never blur or black out. A clue is filled in or swapped for a believable stand-in; a screenshot's leaks all point to one decoy town.
5. When a photo can't be fixed quietly (a famous view, a one-of-a-kind house), the app says so instead of blurring, and offers the deep fix.
6. OpenStreetMap is credited on screen.
7. The app never calls a photo "safe".

## Platform

Vite, React and TypeScript, hosted as static files (Cloudflare Pages). Phones first; desktop shows the same flow side by side for judges.

## Screens

| Screen | Job |
|---|---|
| Landing | Explain the product in one look and get people to check a photo |
| Start | Take or choose a photo, or try a sample |
| Consent | What leaves the phone and what is kept, 18+ |
| Checking | Named steps while the attack runs |
| Found | The band, the clues by type, "Fix quietly" |
| Fixing | Named steps while clues are swapped |
| Result | The AI couldn’t place it: compare slider, show changes, what changed, share |
| Miss | Can't fix quietly: the deep fix, said plainly |
| Share prompt | Asked when sharing the original anyway |

## Demo samples

Front porch (house number, street sign, skyline, location in the file), boarding pass (barcode, name and booking code), ride screenshot (map, pickup address, driver name, driver photo).

## Not in this wireframe

Real photos, dark mode, the deep fix's own screens, and any server call. Every value on screen is sample data.
