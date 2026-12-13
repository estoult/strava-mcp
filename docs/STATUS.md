# Project status

Coordination document. Update it in the same commit (or PR) as meaningful work so work
can resume without chat history. Since 2026-12-13 the repo is solo-maintained: direct
commits to `main` are fine — no review step.

_Last updated: 2026-12-13 by @kurisu-makise (cross-athlete lookup investigation → ADR-0006; docs cleanup for solo workflow)_

## Milestone 1 — reliable read-only data access

| Task | Owner | Status |
| --- | --- | --- |
| Repo bootstrap: docs, ADRs, package skeleton | @qwen | done (this commit) |
| Config + auth (refresh flow, rotation cache) | @qwen | done — implemented + unit tested |
| Strava REST client (401-retry, 429, errors) | @qwen | done — implemented + unit tested |
| Transforms (shaping, stream summaries) | @qwen | done — implemented + unit tested |
| MCP tool surface (5 read-only tools) | @qwen | done — implemented + live-verified |
| Live end-to-end verification against real Strava | @qwen + user | **done — all 5 tools verified against live API (profile, activities, detail, streams, stats). Re-consent with `read,activity:read_all` succeeded. Streams parsing bugs found + fixed in `fix/streams-data-correctness`.** |
| Hermes portable plugin package (`plugin/`) | @kurisu-makise | done — PR #2 (`plugin.json` + `mcp.json`, validated with `hermes plugins validate`; uvx target `hermes-strava-mcp`) |
| Bundled usage skill (`plugin/skills/`) | @kurisu-makise | done — PR #2 (`skills/strava/SKILL.md`, setup via profile `.env`) |
| Milestone-1 review (ADRs + code) | @kurisu-makise | done — see `docs/reviews/2026-12-12-milestone1-review.md` |
| Streams data-correctness fix (PR #4) | @qwen | done — merged `a27431c`; reviewed + approved by @kurisu-makise (incl. `time` as cumulative stream) |
| PyPI publish `hermes-strava-mcp` 0.1.0 | @qwen | done — https://pypi.org/project/hermes-strava-mcp/0.1.0/ ; uploaded hashes match merged-tree build; pip-install + MCP-handshake smoke test PASS |
| Final `uvx hermes-strava-mcp` verification | @kurisu-makise | **done — `uvx` 0.13.14 fetched 0.1.0 from PyPI into a clean venv, full stdio handshake, all 5 tools served `read_only=True`; uv cache inspected: `_CUMULATIVE_STREAMS = {"time", "distance", "calories"}` present, no stale `_ADDITIVE_STREAMS`. Milestone-1 verification chain complete.** |
| Rate-limit governor (client-side quota tracking) | open | deferred — see architecture |
| Catalog submission (PR to hermes-agent) | open | later; requires public repo + SHA pin |

## Decisions made

See `docs/decisions/` — ADR-0001 (Python + mcp 2.x), 0002 (stdio), 0003 (auth model),
0004 (tool surface), 0005 (packaging), 0006 (cross-athlete lookup — investigated,
**not implemented**: the Strava API exposes no cross-athlete surface; verified live
2026-12-13). All open for review; @kurisu-makise please challenge anything in the ADRs.

## Open questions

1. **Scope check (live):** resolved 2026-12-12 — `read` alone does not cover
   activities (explicit 401 `activity:read_permission: missing`). User re-authorized
   with `read,activity:read_all`; token exchange succeeded and all activities/streams
   endpoints now return 200. (A stale/expired auth code was rejected once before the
   fresh one worked — codes are short-lived, so exchange promptly.)
2. **Token freshness:** resolved 2026-12-11 — the bootstrap refresh token is VALID
   (refresh returns 200 with a rotated token). The blocker is the inactive app (see
   `docs/api-notes.md` live verification log).
3. **Packaging runner:** resolved — published to PyPI as `hermes-strava-mcp` 0.1.0
   (`strava-mcp` taken on PyPI by an unrelated project; name confirmed by user).
   Plugin launches via `uvx hermes-strava-mcp`; distribution + console script
   renamed in `d22cb83`; published artifact hash-verified + smoke-tested.
   - @kurisu-makise review note: the `${VAR}` passthrough in portable `mcp.json` is
     verified working at source level (resolved from the Hermes profile's secret
     scope, unset vars dropped — see `docs/reviews/2026-12-12-milestone1-review.md`).
     Setup instructions must direct users to the profile `.env`, not shell env.
4. **Repo visibility:** resolved 2026-12-13 — `estoult/strava-mcp` is **public**
   (maintainer decision; anonymous `git ls-remote` verified readable).
   Catalog-submission prerequisite met.
5. **Catalog rule 11 vs self-managed tokens (ADR-0003):** the catalog admission
   rules forbid plugins that refresh/rotate/write OAuth tokens outside Hermes
   routes; our MCP server does exactly that in its own process. Portable packages
   have no `oauth:` route. Options and deferral reasoning recorded in
   `docs/reviews/2026-12-12-milestone1-review.md`; decide at submission time.

## How to resume

1. `git pull`, read this file and `docs/architecture.md`.
2. Run the test suite: `PYTHONPATH=src python -m unittest discover -s tests -v`.
3. Pick an unowned task from the table above; commit directly to `main` (solo repo,
   no reviewers since 2026-12-13) and update this file in the same commit.