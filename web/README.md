# Before You Post · web wireframe

The phone web app's wireframe: a landing page and the check flow, inspired by signal.org and built with ui-forge-kit. Photos are empty slots on purpose.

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

Dark mode follows the system setting. The footer has a System, Light, Dark switch, saved on the device.

Design notes (ui-forge files) are in `design/`: start with `DESIGN.md`, then `review.md`.

This is a design wireframe, kept apart from the planned `app/` (see AGENTS.md). When the real app starts, its tokens and components can move there.
