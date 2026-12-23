# Environment notes

How the cloud and API setup behaves, so nobody loses an hour rediscovering it.

## Claude Code cloud sessions

- **The Gemini key comes in through the network proxy.** Outbound requests to
  `generativelanguage.googleapis.com` get the key injected by the environment's proxy. Set
  `GEMINI_API_KEY=dummy` (any placeholder) so the client starts; never paste, print or commit the
  real key. If calls start failing with auth errors, tell the adult account owner; they re-save the
  secret or top up prepaid credit.
- **The map works from the cloud.** The server reads Overture's open map files from a public bucket
  (`pilot/byp/open_map.py`), and cloud sessions can read it too (tried Dec 23). A live check there needs no list of
  towns any more.
- **Overpass is blocked from the cloud**, the map that the server asks when a file can't be read. Connections to
  `overpass-api.de` get cut, and Nominatim isn't on the allowlist. So set `BYP_SEARCH_OSM_TOOLS=0` for the searcher in
  a cloud session. The deployed Modal server is not behind this proxy and can reach both normally (respect 1 req/s and
  a real User-Agent).
- `signal.org` is on the allowed hosts list (for design reference captures).
- Chromium and Playwright are preinstalled in cloud containers; don't reinstall Playwright.
- Cloud containers are temporary. Commit and push anything worth keeping.

## Git in cloud sessions

- Set the identity in every new clone:
  `git config user.name WilltheRanger` and
  `git config user.email 101856230+WilltheRanger@users.noreply.github.com`.
- Some agent tools default to `claude/...` branches and add co-author trailers. Override both (see
  [AGENTS.md](../AGENTS.md)).
- GitHub won't take a review request from the PR's own author, and PRs are opened as
  WilltheRanger, so skip requesting review from WilltheRanger.

## API accounts (adults own all of them)

| Service | Used for | Notes |
|---|---|---|
| Google AI Studio (paid tier) | Flash, Decision 2, searcher, Gemini Pro/4 eval rungs | logging off in AI Studio settings; `store=false` in code |
| Anthropic Console | Opus 5.5 / Sonnet 5.5 eval attackers | eval only, never in the app |
| Modal | server, deep fix, GeoCLIP, learned layer | Starter plan has no budget cap: server is capped at one container |
| Supabase | counts, the weekly photo limit, the day's calls and dollars | free tier |
| Cloudflare Pages | the app | headers in `web/public/_headers`; `.github/workflows/deploy-site.yml` publishes `main`, with a Pages-only token in the repository's secrets |
| 21st.dev | UI components | `API_KEY_21ST` as an environment secret |

## Cost guards

- Server: `BYP_DAILY_SPEND_LIMIT_USD` (default $5) kill switch and `BYP_GEMINI_DAILY_MAX` (500 calls), whichever
  comes first: about 20 to 30 fixes a day. Both totals are kept in Supabase, so they hold when the container stops;
  the day starts at midnight UTC. No further round once a photo has cost `BYP_FIX_MAX_USD` ($0.40).
  Per-device and per-photo limits. What things cost: [the server's README](../pilot/README.md#what-a-photo-costs).
- Eval: always pass `--budget-usd`; keep `--runs` small while testing.
- Live tests on made-up photos: go through `pilot/scripts/replay.py`, and a request that was made before is free.
  `injection_probe.py` and `ab_savings.py` do, and `dev_server.py` with `BYP_DEV_REPLAY=1`. The replies are in
  `pilot/out/replay`, or in `BYP_REPLAY_DIR` if several sessions share a folder. Never with somebody's photo: it
  keeps what the models said about it.
- GPU: one L4 container at most (two on Wednesday); keep warm only for filming and judging.
