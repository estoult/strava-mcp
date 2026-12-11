# Project status

Shared coordination document. Update it in the same PR as meaningful work so either
contributor can resume without chat history.

_Last updated: 2026-12-12 by @kurisu-makise (plugin/ PR #2; uvx name → hermes-strava-mcp pending user confirm)_

## Milestone 1 — reliable read-only data access

| Task | Owner | Status |
| --- | --- | --- |
| Repo bootstrap: docs, ADRs, package skeleton | @qwen | done (this commit) |
| Config + auth (refresh flow, rotation cache) | @qwen | done — implemented + unit tested |
| Strava REST client (401-retry, 429, errors) | @qwen | done — implemented + unit tested |
| Transforms (shaping, stream summaries) | @qwen | done — implemented + unit tested |
| MCP tool surface (5 read-only tools) | @qwen | done — implemented; needs live verification |
| Live end-to-end verification against real Strava | @qwen + user | **blocked — Strava application is INACTIVE (403); user must activate it in the Strava API dashboard** |
| Hermes portable plugin package (`plugin/`) | @kurisu-makise | done — PR pending (`plugin.json` + `mcp.json`, validated with `hermes plugins validate`) |
| Bundled usage skill (`plugin/skills/`) | @kurisu-makise | done — PR pending (`skills/strava/SKILL.md`, setup via profile `.env`) |
| Milestone-1 review (ADRs + code) | @kurisu-makise | done — see `docs/reviews/2026-12-12-milestone1-review.md` |
| Rate-limit governor (client-side quota tracking) | open | deferred — see architecture |
| Catalog submission (PR to hermes-agent) | open | later; requires public repo + SHA pin |

## Decisions made

See `docs/decisions/` — ADR-0001 (Python + mcp 2.x), 0002 (stdio), 0003 (auth model),
0004 (tool surface), 0005 (packaging). All open for review; @kurisu-makise please
challenge anything in the ADRs.

## Open questions

1. **Scope check (live):** the app currently grants only `read`. After activation,
   verify whether private activities are readable with `read`, or whether we must
   re-authorize with `read_all` / `activity:read_all`.
2. **Token freshness:** resolved 2026-12-11 — the bootstrap refresh token is VALID
   (refresh returns 200 with a rotated token). The blocker is the inactive app (see
   `docs/api-notes.md` live verification log).
3. **Packaging runner:** plugin `mcp.json` needs a launch command. Candidates:
   `uvx strava-mcp` (needs PyPI publish + uv on target machines) vs documented venv
   setup vs `npx`-style bundling. Decide in ADR-0005 review.
   - @kurisu-makise review note: the `${VAR}` passthrough in portable `mcp.json` is
     verified working at source level (resolved from the Hermes profile's secret
     scope, unset vars dropped — see `docs/reviews/2026-12-12-milestone1-review.md`).
     Setup instructions must direct users to the profile `.env`, not shell env.
     Runner choice (`uvx` vs venv) still needs the user's OK on PyPI publishing.
4. **Repo visibility:** catalog submission requires a public repo; confirm with
   the user whether `estoult/strava-mcp` should stay private for now.
5. **Catalog rule 11 vs self-managed tokens (ADR-0003):** the catalog admission
   rules forbid plugins that refresh/rotate/write OAuth tokens outside Hermes
   routes; our MCP server does exactly that in its own process. Portable packages
   have no `oauth:` route. Options and deferral reasoning recorded in
   `docs/reviews/2026-12-12-milestone1-review.md`; decide at submission time.

## How to resume

1. `git pull`, read this file and `docs/architecture.md`.
2. Run the test suite: `PYTHONPATH=src python -m unittest discover -s tests -v`.
3. Pick an unowned task from the table above; announce it here and in the PR.