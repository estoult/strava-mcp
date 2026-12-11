# Project status

Shared coordination document. Update it in the same PR as meaningful work so either
contributor can resume without chat history.

_Last updated: 2026-12-11 by @qwen_

## Milestone 1 — reliable read-only data access

| Task | Owner | Status |
| --- | --- | --- |
| Repo bootstrap: docs, ADRs, package skeleton | @qwen | done (this commit) |
| Config + auth (refresh flow, rotation cache) | @qwen | done — implemented + unit tested |
| Strava REST client (401-retry, 429, errors) | @qwen | done — implemented + unit tested |
| Transforms (shaping, stream summaries) | @qwen | done — implemented + unit tested |
| MCP tool surface (5 read-only tools) | @qwen | done — implemented; needs live verification |
| Live end-to-end verification against real Strava | @qwen + user | **blocked — Strava application is INACTIVE (403); user must activate it in the Strava API dashboard** |
| Hermes portable plugin package (`plugin/`) | TBD | not started — propose owner in chat |
| Bundled usage skill (`plugin/skills/`) | TBD | not started |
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
4. **Repo visibility:** catalog submission requires a public repo; confirm with the
   user whether `estoult/strava-mcp` should stay private for now.

## How to resume

1. `git pull`, read this file and `docs/architecture.md`.
2. Run the test suite: `PYTHONPATH=src python -m unittest discover -s tests -v`.
3. Pick an unowned task from the table above; announce it here and in the PR.