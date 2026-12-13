# Architecture

## Goal

A standalone MCP server that gives LLM agents reliable, compact, read-only access to one
athlete's Strava data, packaged as a portable Hermes Agent plugin. The server has no
Hermes-specific code: it is ordinary MCP over stdio.

## Layers

```
┌────────────────────────────────────────────────────────────┐
│ Hermes Agent (plugin: mcp.json → stdio server + skill)     │
└───────────────────────────┬────────────────────────────────┘
                            │ MCP (stdio, JSON-RPC)
┌───────────────────────────▼────────────────────────────────┐
│ strava_mcp/server.py   — MCP tool surface (thin)           │
│   tools: get_athlete_profile, get_athlete_stats,           │
│          list_activities, get_activity,                    │
│          get_activity_streams                              │
├────────────────────────────────────────────────────────────┤
│ strava_mcp/transforms.py — pure shaping/aggregation        │
│   (Strava payloads → compact, LLM-friendly dicts)          │
├────────────────────────────────────────────────────────────┤
│ strava_mcp/client.py  — Strava REST client                 │
│   auth header injection, 401 refresh-and-retry,            │
│   429 detection, rate-limit header parsing, errors         │
├────────────────────────────────────────────────────────────┤
│ strava_mcp/auth.py    — OAuth token lifecycle              │
│   refresh flow, 6 h access tokens, refresh-token rotation  │
│   persistence, local encrypted-at-rest-by-OS cache file    │
├────────────────────────────────────────────────────────────┤
│ strava_mcp/config.py  — environment configuration          │
└────────────────────────────────────────────────────────────┘
```

Dependency rule: `server → transforms → (nothing)`, `server → client → auth → config`.
`transforms` is pure and dependency-free so it is trivially unit-testable.

## Component decisions

### Runtime: Python + official `mcp` SDK (2.x)

Python was chosen because the Hermes ecosystem is Python, the `mcp` SDK is maintained
by the MCP project, and both contributors are comfortable with it. The installed SDK is
**2.x**, where `FastMCP` was renamed to `MCPServer` (`mcp.server.mcpserver`); the code
targets that API. Pin `mcp>=2.0,<3` in `pyproject.toml`.

Alternative considered: TypeScript/Node with `@modelcontextprotocol/sdk` (nice for
`npx`-based distribution). Rejected for v1 to keep one runtime; revisit only if
distribution friction becomes real. See ADR-0001.

### Transport: stdio only (v1)

Hermes portable packages and `mcp_servers` both support stdio; it requires no network
exposure, no auth layer of its own, and matches how Hermes launches MCP servers.
Streamable-HTTP can be added later without changing the tool layer. See ADR-0002.

### Authentication: refresh-token flow with local rotation cache

Strava access tokens live 6 hours; refresh tokens rotate on every token request (the
old one is invalidated immediately). The server therefore:

1. Bootstraps from `STRAVA_REFRESH_TOKEN` (env) on first run.
2. Caches `{access_token, expires_at, refresh_token}` in a local state file.
3. On refresh, persists the **new** refresh token from the response.
4. Retreats a 401 from any API call as "token died mid-flight" → force refresh → retry once.
5. Maps `invalid_grant` to a clear, actionable error ("re-authorize the app").

State file location: `%LOCALAPPDATA%\strava-mcp\tokens.json` (Windows) or
`~/.config/strava-mcp/tokens.json` (POSIX), overridable via `STRAVA_MCP_STATE_DIR`.
Written with `0600` where the platform supports it. The file is git-ignored and must
never be committed. See ADR-0003 and `docs/api-notes.md`.

### Error handling matrix

| Situation | Behavior |
| --- | --- |
| Missing/invalid env config | `ConfigError` at first tool call with actionable message |
| No refresh token anywhere | Clear error telling the user how to bootstrap |
| `400 invalid_grant` on refresh | Error: token revoked/expired → re-run OAuth authorization |
| `401` on API call | Force token refresh, retry once, then surface error |
| `429` | `RateLimitedError` incl. remaining quota from headers and next 15-min window boundary |
| `404` | `StravaAPIError` (usually wrong activity id or private activity) |
| Other `>=400` | `StravaAPIError` with status + Sanitized message |
| Network failure | httpx exception wrapped with context; no silent retries beyond the auth retry |

Rate-limit headers (`X-RateLimit-*`, `X-ReadRateLimit-*`) are parsed on every response
for diagnostics; a client-side quota governor is deferred (see STATUS).

### Tool output philosophy

Raw Strava payloads are verbose and noisy. Tools return shaped dicts: units converted
(km, km/h), durations both raw and human-readable, nulls dropped, streams summarized
(stats + downsampled series) instead of thousands of raw points. See `transforms.py`
and ADR-0004.

## Testing strategy

- All unit tests use `httpx.MockTransport` — **no live credentials, no network**.
- Coverage targets: config parsing, token refresh + rotation persistence, 401-retry,
  429 handling, transform purity (unit conversion, downsampling, missing fields).
- Live smoke checks are manual and gated (documented in `docs/development.md`),
  never part of the automated suite.

## Known limitations (v1)

- Single athlete per server instance (the configured app user). Cross-athlete access
  (other profiles, friends lists, name→id lookup) is unavailable in the Strava API —
  investigated 2026-12-13, see ADR-0006.
- Read-only: no uploads, no edits, no webhooks.
- No client-side rate-limit governor yet; relies on Strava's headers + 429s.
- Token cache file protection relies on OS file permissions only.