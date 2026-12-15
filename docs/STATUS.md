# Project status

Coordination document. Update it in the same commit (or PR) as meaningful work so work
can resume without chat history. Since 2026-12-13 the repo is solo-maintained: direct
commits to `main` are fine — no review step.

_Last updated: 2026-12-15 by @kurisu-makise (catalog review response: converted to a
native Hermes plugin with Hermes-managed OAuth — ADR-0007)_

## Milestone 1 — reliable read-only data access

| Task | Owner | Status |
| --- | --- | --- |
| Repo bootstrap: docs, ADRs, package skeleton | @qwen | done (this commit) |
| Config + auth (refresh flow, rotation cache) | @qwen | done — implemented + unit tested; **superseded 2026-12-15 by Hermes-managed OAuth (ADR-0007), code removed** |
| Strava REST client (401-retry, 429, errors) | @qwen | done — ported to `strava_client.py` (credentialed requests, no token handling) |
| Transforms (shaping, stream summaries) | @qwen | done — unchanged, moved to repo root |
| MCP tool surface (5 read-only tools) | @qwen | done — surface preserved as native `strava_*` tools (ADR-0004 names adapted) |
| Live end-to-end verification against real Strava | @qwen + user | **done — all 5 tools verified against live API (profile, activities, detail, streams, stats). Re-consent with `read,activity:read_all` succeeded. Streams parsing bugs found + fixed in `fix/streams-data-correctness`.** |
| Hermes portable plugin package (`plugin/`) | @kurisu-makise | done — then **superseded 2026-12-15**: converted to native plugin at catalog review request (ADR-0007); `plugin/` removed |
| Bundled usage skill (`skills/strava/`) | @kurisu-makise | done — setup rewritten for `hermes auth add strava:strava` |
| Milestone-1 review (ADRs + code) | @kurisu-makise | done — see `docs/reviews/2026-12-12-milestone1-review.md` |
| Streams data-correctness fix (PR #4) | @qwen | done — merged `a27431c`; reviewed + approved by @kurisu-makise (incl. `time` as cumulative stream) |
| PyPI publish `hermes-strava-mcp` 0.1.0 | @qwen | done — https://pypi.org/project/hermes-strava-mcp/0.1.0/ ; **superseded** (no new versions; consider deprecating on PyPI) |
| Final `uvx hermes-strava-mcp` verification | @kurisu-makise | **done** (historical — the uvx launch path no longer exists after the native conversion) |
| Catalog submission (PR NousResearch/hermes-agent#168729) | @kurisu-makise | done — entry `plugin-catalog/strava.yaml`; restructured per teknium1's review (native plugin, Hermes-managed OAuth, re-pinned) |
| Rate-limit governor (client-side quota tracking) | open | deferred — see architecture |

## Milestone 2 — catalog review response (2026-12-15)

Review: teknium1, CHANGES_REQUESTED on PR #168729 — pin the exact release;
replace self-managed OAuth with Hermes-managed OAuth (profile-scoped
credentials, public credentialed request API); re-pin the entry.

| Task | Owner | Status |
| --- | --- | --- |
| Feasibility: Hermes-managed OAuth route for this plugin | @kurisu-makise | done — only native plugins can use `oauth:` + `credentialed_provider_request`; portable packages structurally cannot (ADR-0007 Context) |
| Convert repo to native plugin (flat root layout) | @kurisu-makise | done — `plugin.yaml` (oauth entry `strava`), `__init__.py`, `tools.py`, `strava_client.py`, `transforms.py`, `skills/` |
| Remove self-managed token lifecycle | @kurisu-makise | done — `src/strava_mcp/` (auth/config/client/server/__main__), `plugin/mcp.json`, `plugin/plugin.json`, `scripts/` deleted |
| Test suite rewrite (offline, stubbed credentialed API) | @kurisu-makise | done — 56/56 unittest, stdlib-only |
| `hermes plugins validate` | @kurisu-makise | done — all checks pass incl. `oauth — clients valid` + isolated `register()` probe |
| Docs: ADR-0007 + supersede notes, README/development/STATUS/architecture | @kurisu-makise | done (this commit) |
| Re-pin catalog entry (new SHA, 0.2.0, no subdir, oauth disclosures) | @kurisu-makise | done — fork branch `catalog-add-strava` re-pinned to this commit's SHA |
| Install-before-sign-in ordering (smoke-test discovery 2026-12-15) | @kurisu-makise | done — `hermes auth add strava:strava` resolves OAuth clients from *installed* plugins; SKILL/README/development docs corrected |
| Live sign-in + tool smoke test on real Strava | user | **open — `hermes auth add strava:strava` needs the user's terminal (browser consent); then one `strava_get_athlete_profile` call** |

## Decisions made

See `docs/decisions/` — ADR-0001 (Python + mcp 2.x; mcp SDK removed by
ADR-0007), 0002 (stdio; superseded by ADR-0007), 0003 (auth model; **superseded
by ADR-0007**), 0004 (tool surface), 0005 (packaging; superseded by ADR-0007 —
native plugin), 0006 (cross-athlete lookup — investigated, **not implemented**),
0007 (Hermes-managed OAuth + native plugin conversion — **current auth/packaging
truth**).

## Open questions

1. **Scope check (live):** resolved 2026-12-12 — `read` alone does not cover
   activities (explicit 401 `activity:read_permission: missing`). User re-authorized
   with `read,activity:read_all`; token exchange succeeded and all activities/streams
   endpoints now return 200. (A stale/expired auth code was rejected once before the
   fresh one worked — codes are short-lived, so exchange promptly.)
2. **Token freshness:** resolved 2026-12-11 — the bootstrap refresh token is VALID
   (refresh returns 200 with a rotated token). The blocker was the inactive app.
3. **Packaging runner:** resolved — published to PyPI as `hermes-strava-mcp` 0.1.0;
   the uvx launch path was removed by the native conversion (ADR-0007).
4. **Repo visibility:** resolved 2026-12-13 — `estoult/strava-mcp` is **public**.
5. **Catalog rule 11 vs self-managed tokens (ADR-0003):** **resolved 2026-12-15** —
   teknium1's review on PR #168729 answered the question the PR description raised:
   use Hermes-managed OAuth with profile-scoped credentials and the public
   credentialed request API. Implemented by converting to a native plugin
   (ADR-0007); catalog rule 11 is now satisfied by construction.
6. **api-v3.strava.com migration (watch):** Strava announced a base-URL migration
   (2027-01-04). If `www.strava.com/api/v3` stops serving, add `api-v3.strava.com`
   to the `oauth:` entry's `hosts` and switch `STRAVA_API_BASE` in
   `strava_client.py`.
7. **PyPI deprecation:** dropped by maintainer decision (2026-12-15) —
   `hermes-strava-mcp` 0.1.0 stays on PyPI as a historical artifact; no
   deprecation planned.

## How to resume

1. `git pull`, read this file and `docs/architecture.md`.
2. Run the test suite (offline, no credentials):
   `.venv/bin/python -m unittest discover -s tests -v`.
3. Run the admission gate: `hermes plugins validate .` (add
   `--catalog-entry <yaml>` when touching catalog-visible behavior).
4. Pick an unowned task from the tables above; commit directly to `main` (solo repo,
   no reviewers since 2026-12-13) and update this file in the same commit.