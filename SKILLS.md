# SKILLS.md

Which agent skills this project uses, how to install them, when to load each one, and the
project-specific rules that sit on top of them. Read this before any UI or design work, and before
asking a coding agent to build a screen.

A **skill** is a folder with a `SKILL.md` (plus references and scripts) that an agent loads to
follow a tested workflow instead of improvising. Claude Code loads skills with its Skill tool or a
`/skill-name` command. Other agents (Codex, Cursor) can read the same `SKILL.md` files as plain
instructions.

---

## Contents

1. [Install](#install)
2. [The ui-forge-kit skills](#the-ui-forge-kit-skills)
3. [Project rules that override the skills](#project-rules-that-override-the-skills)
4. [Which skill for which job](#which-skill-for-which-job)
5. [Recommended flow for Before You Post screens](#recommended-flow-for-before-you-post-screens)
6. [Other useful Claude Code skills](#other-useful-claude-code-skills)
7. [Using the skills with other agents](#using-the-skills-with-other-agents)
8. [Troubleshooting](#troubleshooting)

---

## Install

All UI skills come from one Claude Code plugin:
**[WilltheRanger/ui-forge-kit](https://github.com/WilltheRanger/ui-forge-kit)**.

### Claude Code on your laptop

```
/plugin marketplace add WilltheRanger/ui-forge-kit
/plugin install ui-forge-kit@ui-forge-kit
```

### Claude Code cloud sessions (and automatically for everyone in this repo)

This repo's `.claude/settings.json` already enables the plugin, so a Claude Code session opened in
this repo should offer the skills without the commands above:

```json
{
  "extraKnownMarketplaces": {
    "ui-forge-kit": { "source": { "source": "github", "repo": "WilltheRanger/ui-forge-kit" } }
  },
  "enabledPlugins": { "ui-forge-kit@ui-forge-kit": true }
}
```

When installed as a plugin, the skills load with a prefix:
`ui-forge-kit:ui-forge`, `ui-forge-kit:ui-director`, `ui-forge-kit:uxui-workflow`,
`ui-forge-kit:unslop`. If you copied them into `~/.claude/skills` instead, use the bare names.

### Extras the kit expects

- **shadcn MCP**: bundled in the plugin's `.mcp.json` (`npx shadcn@latest mcp`). Needs Node.
- **21st.dev**: connect it as a claude.ai connector, and set `API_KEY_21ST` as a secret in your
  cloud environment or shell. **Never commit or paste the key.** (Keys belong to an adult on the
  team, like every other API key.)
- **Component registries**: once `app/components.json` exists, add:

  ```json
  "registries": {
    "@magicui": "https://magicui.design/r/{name}.json",
    "@react-bits": "https://reactbits.dev/r/{name}.json"
  }
  ```

- Figma, Awwwards and Playwright MCPs are optional. Awwwards and Playwright are local tools and may
  be missing in cloud sessions; the skills fall back to other screenshot tools.

---

## The ui-forge-kit skills

### `ui-forge` (orchestrator)

**What:** the end-to-end UI framework, in four gated stages:

| Stage | What happens | Delegates to | Writes |
|---|---|---|---|
| 1. Inspire | 9 to 12 references (Awwwards, 21st.dev, Magic UI, React Bits, Figma, galleries) and real assets | itself | `inspo.md` |
| 2. Direct | requirements → UX → three directions, pick one, three variations, pick one; a colour plan | `uxui-workflow` | `requirements.md`, `design-brief.md`, design system |
| 3. Create | hierarchy map, component manifest, 21st.dev-first sourcing, static build then motion pass | `ui-director` | code, `components.md`, `21st-board.md` |
| 4. Verify | critique loop, fidelity %, two judges on different models, unslop and accessibility audits | `ui-director` + extra lenses | `review.md`, `DESIGN.md` |

**When:** a new screen or page from scratch with full research and review, or "make this the best
UI we can". Invoke with `/ui-forge` (or `/ui-forge verify` to jump to a stage). It resumes from
whichever of `inspo.md`, `design-brief.md`, `components.md`, `review.md` exists.

**Know before you start:** it asks its kickoff questions once (target fidelity, judge pass score,
time budget, 21st.dev intensity), then **stops at every 🛑 checkpoint for a human decision**. The
human, not the agent, picks directions. Budget real time for it; it is not a five-minute tool.

### `ui-director` (composition and critique)

**What:** builds interfaces by **composing vetted libraries** (shadcn/ui, Radix or Base UI, Sonner,
Vaul, cmdk, NumberFlow, Magic UI, Aceternity, 21st.dev) instead of hand-rolling them, plans
**visual hierarchy before choosing components**, and runs a multi-lens critique until the result
reads as professional.

Its core rules:

- **Compose, don't invent.** You may write layout, tokens, copy, glue and thin styling wrappers.
  Every interactive primitive (dialog, sheet, toast, tabs, slider...), animated number, chart and
  showpiece effect comes from a library.
- **Hierarchy map first:** for each screen, name the user's one job, exactly one L1 focal point,
  2 to 4 L2 supports, L3 detail, L4 chrome, the reading path, and the **spectacle budget**.
- **Component manifest:** every element gets a library component with a reason and an install line.
- **Critique loop:** score the rubric, fix in batches, repeat.

**When:** building, redesigning, restyling or critiquing any screen, or when something "looks AI".
Invoke with `/ui-director build ...`, `redesign`, `critique` or `polish`.

### `uxui-workflow` (requirements → UX → UI)

**What:** a double-diamond workflow. Phase 1 interviews and writes `requirements.md`; phase 2
explores three solution concepts and writes `ux-brief.md` and `design-brief.md`; phase 3 runs the
rule of three on a design canvas (3 directions, pick one, 3 variations, pick one) and locks a
design system. Licence: MIT (Jad, AI Tooltip).

**When:** a feature whose problem isn't defined yet (for example, the share nudge or screenshot
mode's flow). Usually reached through `ui-forge` Stage 2 rather than on its own.

### `unslop` (de-AI pass)

**What:** turns vibecoded, AI-looking UI into a designed interface. Audits against a list of tells
(`references/signs.md`), then fixes **in this order**: spacing, colour, icons, copy, type, layout,
details, visuals, motion. Principle: quiet chrome, one bright element per screen. Licence: CC BY 4.0
(Damir Sokolovsky, keep the credit in any copy).

**When:** a screen works but looks generic: purple gradients, glows, gradient text, emoji labels,
"New ✨" badges, uppercase tracked labels, pulsing dots, uneven spacing. Run it on every screen
before demo filming. Invoke with `/unslop`.

---

## Project rules that override the skills

The skills' own precedence puts the user's brief and project files above the skills. For this
project, these are the brief. **If a skill suggests something below, the project rule wins.**

### Threat-model rules (non-negotiable)

- **No blur, pixelation or black boxes anywhere in the UI**, not even as an illustration of "before".
- **Never show the AI's guess, a distance, a guess pin or coordinates.** The verdict is a band in
  words: "An AI could find your block" / "your town" / "The AI was far off" / "We couldn't check
  this one". No "300 ft away", no "400 miles away", no map pin of the guess. (The design
  inspiration doc's sample proof line predates this rule; don't copy it.)
- **Never say "safe"** ("Safe to post"). Say what it passed: "Passed our check".
- **No numeric privacy score as the headline.** A plain verdict.
- **Show OpenStreetMap credit** wherever map data appears.
- Consent screen, AI notice and 18+ confirmation come before any photo leaves the phone. Don't
  design them away to shorten the flow.

### Design direction

- **A calm privacy tool, not a hacker tool.** The user's photo is the biggest thing on screen;
  chrome is quiet and neutral with **one accent colour**. No fear-red dashboards, terminal fonts,
  hacker green.
- **One bright element per screen** (unslop's rule fits ours): on the result screen it's the
  before/after compare.
- **Type:** Inter. Headings **weight 600, sentence case** at Signal-like sizes (not Signal's 800
  Title Case). Weights 400/500/600 only, about five sizes, tabular figures for numbers.
- **Icons:** one line set (lucide), one size and stroke. **No emoji** anywhere.
- **Spacing** on a 4 px scale. One primary and at most one secondary action per view.
- **Motion:** almost none. One purposeful animation (scan → verdict), transform and opacity only,
  respects reduced motion. No pulse, float, parallax, `transition-all` or hover-scale.
- **Copy:** few words, plain, specific nouns (photo, post, location, who can see it). No hype
  words, no exclamation marks, no "AI-powered", no fake stats, no "Trusted by".

The full pass/fail list used to review the wireframe is in the project files at
`wireframe-review/checklist.md` (with Signal reference screenshots in `wireframe-review/signal-ref/`).

### Screens and the patterns to borrow

| Screen | L1 (focal point) | Borrow from | Component hints |
|---|---|---|---|
| Landing / upload | the drop zone with 3 sample photos (porch, boarding pass, screenshot) | Signal, Proton, Mullvad tone; Remove.bg drop zone | shadcn button, card |
| Mode picker | two large cards: Photo, Screenshot (pre-select by image size) | | shadcn card / toggle group |
| Consent + 18+ | one sentence on what leaves the phone and that an AI checks it | Apple privacy prompts | shadcn dialog or sheet, checkbox |
| Scanning | the photo with dots appearing on found clues | Google Lens; named steps instead of a spinner | a stepper, not a spinner |
| Findings | the photo with numbered dots tied to a list | Google Lens pins; 1Password Watchtower grouping (Text, Landmarks, Codes, Hidden data), one fix per row; Apple Safety Check honesty | shadcn list/accordion, sheet |
| Before / after (demo screen) | the compare slider | Dice UI compare slider or Motion Primitives image comparison (21st.dev); "show changes" outline toggle | 21st.dev compare slider |
| Verdict | band in words + "tested against" | Have I Been Pwned 2.0: small celebration on pass, clear warning on fail, details one tap away | shadcn alert, sheet |
| Couldn't fix | plain message + Deep fix + "try another photo" | Apple Safety Check | |
| Share nudge | one sentence, "Share fixed photo" primary, "Share original anyway" as plain text | Twitter read-before-retweet | |
| Screenshot result | side-by-side original vs swapped, labelled "Swapped, not blurred" | | |

Maps (decoy maps in screenshot mode) use **MapLibre** with a light, low-detail style.

---

## Which skill for which job

| You want to... | Load |
|---|---|
| Design and build a new screen from scratch, with research and review | `ui-forge` |
| Build or restyle one screen or component quickly, with good hierarchy | `ui-director` (`build` or `redesign`) |
| Figure out the flow for a feature before any screens | `uxui-workflow` |
| Make a working screen stop looking AI-generated | `unslop` |
| Review a screen before a demo or PR | `ui-director critique`, then `unslop` audit |
| Pick a component for a job (toast, sheet, slider, command menu) | `ui-director`'s `references/component-map.md` |
| Fix colours | `ui-forge`'s `references/color.md` |

Load one skill at a time, when its phase arrives. Several are long, and loading everything at once
buries the brief.

---

## Recommended flow for Before You Post screens

Build week is short, so use the kit at the right weight:

1. **Demo-critical screens (before/after compare, verdict, landing):** run `ui-forge` end to end,
   or start at Stage 3 if the wireframe already settled the direction. These carry the video and
   the judges' first impression.
2. **Supporting screens (consent, scanning, findings, share nudge, screenshot mode):**
   `ui-director build` against the tokens and components the demo screens already use.
3. **Every screen, before filming (Wed night re-record, Thu lock):** `unslop` audit, then
   `ui-director critique`. Fix in batches.
4. **Record decisions** in `DESIGN.md` (tokens, components, rules) so later sessions and teammates
   inherit them instead of reinventing.

Product lead makes final design calls. The skills recommend; a human picks at every 🛑.

---

## Other useful Claude Code skills

These ship with Claude Code; use them where they fit:

| Skill | Use for |
|---|---|
| `/code-review` | review a diff or PR for correctness bugs before asking for a merge |
| `/security-review` | review pending changes for security issues; run it on anything touching the server, limits, uploads or model prompts |
| `/simplify` | clean up changed code (quality only, not bugs) |
| `/run` | launch the app and see a change working |
| `/init` | don't run it here; `CLAUDE.md` already points at `AGENTS.md` |

The repo's `CLAUDE.md` imports [AGENTS.md](AGENTS.md), so Claude Code sessions pick up the agent
rules automatically.

---

## Using the skills with other agents

- **Codex:** the `unslop` skill ships an `agents/openai.yaml`, and any `SKILL.md` can be given to
  Codex as instructions. Point it at the skill folder in a local clone of ui-forge-kit.
- **Cursor / Copilot / others:** paste or reference the relevant `SKILL.md` and its
  `references/` files. They are plain Markdown.
- Whatever the agent, [AGENTS.md](AGENTS.md) and the project rules above still apply.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| Skills don't show up in a cloud session | Check `.claude/settings.json` is on your branch; run `/plugin` to see if `ui-forge-kit` is enabled; install it with the commands under Install. |
| `ui-forge-kit:ui-director` not found | You installed by copying folders; use the bare name `ui-director`. |
| 21st.dev install commands fail | `API_KEY_21ST` isn't set in the environment. Ask the adult account owner to add it as a secret; never paste it. |
| Playwright: "Chromium distribution 'chrome' is not found" | `npx playwright install chrome` locally, or let the skill fall back to another screenshot tool. |
| Awwwards MCP missing | Expected in cloud sessions; the verify stage skips those lenses. |
| A skill suggests a blur, a distance, a score or "safe" | The project rules above win. Ignore that suggestion. |
