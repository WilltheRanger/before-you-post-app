# Before You Post · web wireframe

The phone web app's wireframe: a landing page and the check flow, inspired by signal.org and built with ui-forge-kit. The sample photos are AI-made and every place, name and person in them is made up; the ride screenshot is drawn in code. See `design/assets.md`.

```sh
cd web
npm install
npm run dev        # http://localhost:5173
npm run build      # typecheck, then a static build in dist/
```

| Route | What |
|---|---|
| `#/` | landing page |
| `#/check` | the app flow; `?sample=porch\|pass\|screenshot` and `?step=consent\|found\|result\|miss\|unknown` jump to a state |
| `#/screens` | every app screen in phone frames |

The page opens light. The footer has a Light, Dark, System switch, saved on the device. Take full-page screenshots with reduced motion on, or sections below the fold will still be waiting to rise in.

Design notes (ui-forge files) are in `design/`: start with `DESIGN.md`, then `review.md`.

This is a design wireframe, kept apart from the planned `app/` (see AGENTS.md). When the real app starts, its tokens and components can move there.
