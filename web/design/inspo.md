# Inspiration

Stage 1. The brief named one reference: signal.org. It was opened in a real browser (Playwright, Chromium) on Dec 20, 2026 at 1440 and 390 wide, with the home, download, blog and donate pages captured, styles probed from the live DOM, and its one animation read frame by frame from `signal.org/animations/encryption-animation.svg`.

Captures live in the project files, not in the repo (they are Signal's pages): `/mnt/project-files/wireframe/references/`.

## What signal.org does, measured

| Part | Value |
|---|---|
| Container | 1344 wide, 48 side padding |
| Nav | 89 tall, wordmark left, text links and one filled button right, no hairline |
| Hero | flat periwinkle block `#9DBBF8`, about 680 tall; text left, two phones right, hanging past the block's bottom edge |
| Hero button | white, 50 tall, radius 8, 20px 600 in the accent, a faint shadow |
| Info sections | text in a third (432 wide), a rounded panel in two thirds (648 to 680 wide, radius 16), sides alternate |
| Panel fills | flat pastels: teal `#A5CAD5`, lilac, periwinkle |
| Features band | `#F6F6F6` with 2 × 2 white cards, radius 16, faint shadow |
| Footer | dark `#3C3744` |
| Type | Inter Variable; h1 60/64, h2 40/44, h3 28/32 at weight 800; body 16 to 20 |
| Color | text `#1B1B1B`, secondary `#404654`, one accent `#2C6BED` (hover `#1851B4`) |
| Motion | colour transitions only (about 0.3s). No scroll reveals, no parallax. One animation: the encryption panel |
| Encryption panel | a 20s loop: typing dots, then a ciphertext chip with a lock, then letters decrypt one by one; spline easing (.333 0 .667 1), moves of 170 to 330ms with long holds |

## Borrow

- The asymmetric hero on one flat colour block, the product hanging past its bottom edge.
- Information sections as text in a third beside a rounded flat panel in two thirds, alternating sides.
- One accent colour, near-black text, a dark footer.
- Few words: a short heading and one or two sentences per section.
- One animation that explains the product, modelled on the encryption panel: here a photo is read clue by clue and a chip rolls into the verdict.

## Avoid

- Signal's 800-weight Title Case headings. The kit caps weight at 600 and wants sentence case. Sizes and tight leading are kept.
- Signal's blue. Our product is not Signal, so direction B takes a colour from its own world (see `design-brief.md`). Direction A keeps a Signal-like blue for comparison.
- The donation banner and other Signal-only furniture.

## Other references from the team's design doc

"Before You Post: design inspiration" (Dec 19) asks for a calm privacy-tool look, a plain verdict over a numeric score, and a before/after compare slider as the demo screen. Proton and Mullvad pages were on the list but their hosts are blocked here, so they were not captured.
