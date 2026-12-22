# UI progress

uxui-workflow phases and the decisions taken, newest last.

| Date | Step | Decision | By |
|---|---|---|---|
| Dec 20 | Brief | Wireframe first, inspired by signal.org, built with ui-forge-kit; images left blank; a second thread verifies against the kit's rules | owner |
| Dec 20 | Phase 1 · Requirements | Taken from the plan and design docs (`requirements.md`) | builder |
| Dec 20 | Phase 2 · UX | Flow: start, consent, checking, found, fixing, result, miss, share prompt; three samples | builder, from the plan |
| Dec 20 | Phase 3 · UI, round 1 | Three hero directions at `#/directions`: A colour block, B street sign, C night porch | builder |
| Dec 20 | Pick | B recommended and built out; A and C kept one prop away | builder |
| Dec 20 | Palette | The owner approved a new palette and style: ink, paper, one blue accent, tinted verdict chips, one gradient, navy dark mode. It replaces A, B and C; `#/directions` removed | owner |
| Dec 20 | Variations | The rule of three for variations was folded into the directions, since the brief asked for one wireframe | builder |
| Dec 20 | Stage 4, rounds 0 and 1 | See `review.md` | builder, judge B |
| Dec 20 | Stage 4, round 2 | Judge A's six fixes and the owner's palette, together. See `review.md` | builder, judge A, owner |

## Where to look

| Route | What |
|---|---|
| `#/` | the landing page |
| `#/check` | the app flow; `?sample=porch\|pass\|screenshot` plays a sample, and `&step=found\|fixing\|result\|miss\|unknown` jumps to a step of it. What only an own photo gets (consent, "not scored") is on `#/screens` |
| `#/login`, `#/signup`, `#/photos`, `#/settings` | accounts, saved photos and settings (round 8; a preview that stays in the browser) |
| `#/screens` | every app screen in phone frames, in journey order |
