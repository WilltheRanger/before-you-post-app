# Forge settings

ui-forge kickoff, recorded Dec 20, 2026. The owner asked for the work while away, so the kit's defaults are used. Any of them can change.

| Setting | Value |
|---|---|
| Target fidelity | 95% (default) |
| Judge pass score | 9/10 (default) |
| Rubric pass bar | every lens at 4 or more, and both judges at the pass score |
| Time budget | this build session: one judged round plus fixes, then hand-off for review |
| 21st.dev intensity | deep (default), but unreachable here, see `21st-board.md` |
| Scope | wireframe first. Images stay empty on purpose ("Leave images or visuals needed blank") |
| Verification | a separate reviewer thread checks the build against the kit's rules, at the owner's request |

## Stage status

| Stage | Status | Output |
|---|---|---|
| 1 · Inspire | done, narrowed to signal.org by the brief | `inspo.md` |
| 2 · Direct | requirements taken from the plan and design docs; three directions built, then replaced by the owner's palette | `requirements.md`, `design-brief.md` |
| 3 · Create | static and motion built in one pass (wireframe) | the code, `components.md`, `motion-spec.md`, `assets.md` |
| 4 · Verify | judge B round 1 fixed; judge A (reviewer thread) passed round 1 with six fixes, now in; waiting on judge A's round 2 | `review.md`, `DESIGN.md` |

The direction gate closed on Dec 20, when the owner approved a new palette and style (see `design-brief.md`). The static design gate is open until the reviewer's round 2.

## What this session could not reach, and what replaced it

| Kit step | Status | Used instead |
|---|---|---|
| 21st.dev MCP, `API_KEY_21ST` | not connected | Radix, Vaul and Sonner from npm, the same primitives shadcn wraps |
| shadcn MCP, Magic UI, React Bits | not connected; hosts blocked | as above |
| Awwwards MCP (motion recording, audits) | not connected | Playwright captures of signal.org, frame-by-frame read of its SVG animation |
| impeccable, design-taste-frontend, stop-slop, animate | not installed | the unslop and ui-director checklists applied by hand, plus one fresh judge on another model |
| Figma | not connected | the screens board at `#/screens` |
| Blocked hosts | proton.me, mullvad.net, cdn.jsdelivr.net, rsms.me (21st.dev, ui.shadcn.com and magicui.design were opened on Dec 20, after the build) | Inter from npm (`@fontsource-variable/inter`) |
