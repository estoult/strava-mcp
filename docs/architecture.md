# Architecture

## Goal

A **native Hermes Agent plugin** that gives LLM agents reliable, compact,
read-only access to one athlete's Strava data. Hermes owns the Strava OAuth
lifecycle end to end; the plugin contains no token-handling code at all.

## Layers

```
┌──────────────────────────────────────────────────────────────┐
│ Hermes Agent (plugin host)                                    │
│  plugin.yaml → oauth entry `strava` + register(ctx) tools     │
│  hermes auth add strava:strava → profile auth.json grant      │
│  (Hermes refreshes + rotates; bearer attached by core only)   │
└───────────────────────────┬──────────────────────────────────┘
                            │ credentialed_provider_request("strava", "GET", url)
┌───────────────────────────▼──────────────────────────────────┐
│ strava_client.py  — Strava REST over the credentialed API    │
│   URL building, 429 detection, rate-limit header parsing,    │
│   status → error mapping (never sees a token)                │
├──────────────────────────────────────────────────────────────┤
│ transforms.py — pure shaping/aggregation                     │
│   (Strava payloads → compact, LLM-friendly dicts)            │
├──────────────────────────────────────────────────────────────┤
│ tools.py — the five strava_* tools (ctx.register_tool)       │
│   arg validation, pagination, error-JSON contract            │
└──────────────────────────────────────────────────────────────┘
```

Dependency rule: `tools → transforms` and `tools → strava_client → (Hermes
credentialed API, lazily imported)`. `transforms` is pure and dependency-free
so it is trivially unit-testable; `strava_client` imports `hermes_cli` only
inside `request()` so the module loads (and tests run) offline.

## Component decisions

### Native plugin, not an MCP server

The catalog review (PR #168729) required Hermes-managed OAuth with profile-
scoped credentials and the public credentialed request API. Both exist only
for **native** plugins (`plugin.yaml` + `oauth:` +
`credentialed_provider_request`, in-process, caller-attributed to the plugin
directory); portable Agent Plugins v1 packages structurally cannot use them.
The repo is therefore a flat-root native plugin (ADR-0007). The old
stdio/MCP packaging (PyPI `hermes-strava-mcp`, `uvx`) is superseded.

### Authentication: Hermes-managed OAuth

`plugin.yaml` declares the OAuth entry:

```yaml
oauth:
  - id: strava
    authorize_url: https://www.strava.com/oauth/authorize
    token_url: https://www.strava.com/oauth/token
    scopes: [read, activity:read_all]
    client_id_env: STRAVA_CLIENT_ID
    client_secret_env: STRAVA_CLIENT_SECRET
    redirect_host: localhost
    hosts: [www.strava.com]
```

`hermes auth add strava:strava` runs the browser PKCE flow; the grant is
stored in the **active profile's `auth.json`** (`plugin_oauth` section —
profile-scoped, not a shared store). Hermes refreshes before expiry
(2-minute margin), persists Strava's rotated refresh token under the
auth-store lock, and retires dead grants automatically. Plugin code never
sees, stores or refreshes a token; the bearer is attached by Hermes core only
for the declared host (`www.strava.com`, HTTPS:443). See ADR-0007 and
`docs/api-notes.md` for the Strava-side facts (6 h access tokens, rotating
refresh tokens, `invalid_grant` → re-consent).

`redirect_host: localhost` matches the app's Authorization Callback Domain
(`localhost`) that Strava apps register for personal use; the listener binds
127.0.0.1 either way.

### Error handling matrix

| Situation | Behavior |
| --- | --- |
| No signed-in grant / revoked / entry changed | `ProviderNotSignedIn` → `StravaAuthRequired` naming `hermes auth add strava:strava` |
| `AuthError` code (missing client env, invalid client, invalid scope, refresh failed) | `StravaAuthRequired` with a per-code actionable message |
| `PermissionError` from the credentialed API (host allowlist) | `StravaAPIError(0)` — configuration or plugin bug, never retried |
| `429` | `RateLimitedError` incl. next 15-min window boundary (headers parsed for diagnostics) |
| `401` | `StravaAuthRequired` (grant died mid-flight; Hermes owns refresh — no silent retry) |
| `404` | `StravaAPIError` (usually wrong activity id or private activity) |
| Other `>=400` | `StravaAPIError` with status + sanitized message |
| Network failure | Propagates to the tool handler's isolation wrapper → `{"error": ...}` JSON |
| Any unexpected exception / `SystemExit` in a handler | Isolated: logged type name + `{"error": ...}`; `KeyboardInterrupt` stays an interrupt |

Handlers never raise into the agent turn: every failure returns
`{"error": <actionable message>}` JSON, no tracebacks.

### Tool output philosophy

Raw Strava payloads are verbose and noisy. Tools return shaped dicts: units
converted (km, km/h), durations both raw and human-readable, nulls dropped,
streams summarized (stats + downsampled series) instead of thousands of raw
points. See `transforms.py` and ADR-0004.

## Testing strategy

- All unit tests are **offline**: `tests/plugin_env.py` stubs
  `hermes_cli.plugin_provider_requests` / `hermes_cli.auth_constants` and
  loads the repo-root package exactly like the Hermes loader does.
- Coverage targets: URL building + status mapping (client), arg validation,
  pagination, shaping, error-JSON contract, tool/skill registration,
  manifest invariants (PyYAML optional).
- **No live Strava calls in the automated suite** (repo rule). Live checks
  are manual and opt-in via real Hermes sessions.

## Known limitations

- Single athlete per Hermes profile sign-in. Cross-athlete access (other
  profiles, friends lists, name→id lookup) is unavailable in the Strava API —
  investigated 2026-12-13, see ADR-0006.
- Read-only: no uploads, no edits, no webhooks.
- No client-side rate-limit governor yet; relies on Strava's headers + 429s.
- `www.strava.com` only: if Strava's announced `api-v3.strava.com` migration
  (2027-01-04) breaks the current base URL, switch `STRAVA_API_BASE` and add
  the new host to the `oauth:` entry (STATUS open question 6).