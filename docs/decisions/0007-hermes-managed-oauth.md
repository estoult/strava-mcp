# ADR-0007: Hermes-managed OAuth; conversion to a native Hermes plugin

- Status: accepted (2026-12-15) — supersedes ADR-0003 (auth model) and the
  packaging/runtime decisions of ADR-0001 (mcp SDK) and ADR-0002 (stdio)
- Date: 2026-12-15

## Context

Catalog review of NousResearch/hermes-agent PR #168729 (teknium1,
2026-12-15, CHANGES_REQUESTED) asked for:

1. `plugin/mcp.json:7` starts an unversioned `uvx hermes-strava-mcp` — pin the
   exact release built from the reviewed source.
2. `src/strava_mcp/auth.py:91–156` manages the OAuth refresh token itself and
   `config.py` defaults to a shared store — "Please use Hermes-managed OAuth
   with profile-scoped credentials and the public credentialed request API
   instead."
3. Re-pin the catalog entry after these changes.

This answers the open question the PR description raised (catalog rule 11 vs
self-managed tokens): the reviewer wants the plugin's third-party token
lifecycle inside Hermes's own OAuth machinery, not in the plugin's process.

Feasibility findings (verified against the local Hermes checkout, 2026-12-15):

- **Hermes-managed OAuth exists for native plugins**: an `oauth:` entry in
  `plugin.yaml` (`hermes_cli/plugin_oauth.py`, added in `b1b4effe51`, first
  contained in tag `rc.1-v0.22.3`). Sign-in is `hermes auth add <plugin>:<id>`
  (browser PKCE flow); the grant lives in the **active profile's `auth.json`**
  under the `plugin_oauth` section — profile-scoped, exactly what the review
  asked for. Hermes refreshes before expiry (2-minute margin), persists
  Strava's rotated refresh token under the auth-store lock, and retires dead
  grants automatically.
- **The public credentialed request API** is
  `hermes_cli.plugin_provider_requests.credentialed_provider_request(provider,
  method, url, ...)` → `ProviderResponse`. The caller is attributed by stack
  frame to the installed plugin directory that declares the provider; the
  bearer is attached only for the entry's declared `hosts` (HTTPS:443). Plugin
  code never sees the token.
- **Portable Agent Plugins v1 packages cannot use this route**: their `env`
  values are package data (not secrets), and the credentialed API is
  in-process, attributed to the native plugin directory — an out-of-process
  `uvx` MCP server can never call it. No `oauth:` seam for portable packages
  exists upstream (verified against origin/main, 2026-12-15).

Therefore the only route that satisfies the review is to convert this repo
from a portable uvx-MCP package into a **native Hermes plugin**. That also
dissolves review point 1: there is no subprocess and no unversioned launch to
pin — the catalog pins the repo SHA and Hermes loads the code in-process.

## Decision

1. **Convert to a native plugin** (flat repo root, loader convention):
   `plugin.yaml` (`manifest_version: 1`, `kind: standalone`, `oauth:` entry
   `strava`), `__init__.py` with `register(ctx)`, `tools.py`,
   `strava_client.py`, `transforms.py`, `skills/strava/SKILL.md`.
2. **Hermes manages the whole token lifecycle.** The manifest declares
   `client_id_env: STRAVA_CLIENT_ID` / `client_secret_env:
   STRAVA_CLIENT_SECRET`; `hermes auth add strava:strava` signs in; grants are
   stored in the profile's `auth.json`, refreshed and rotated by Hermes. The
   plugin contains no refresh logic, no token cache and no state directory
   (ADR-0003's `tokens.json` design is removed).
3. **All API calls go through `credentialed_provider_request`** with provider
   `strava`; the declared host is `www.strava.com`.
   `requires_hermes: ">=0.22.3"` — the version where the `oauth:` route and
   the credentialed request API ship together.
4. **Tool names gain a `strava_` prefix** (native-plugin convention, avoids
   collisions in the shared tool namespace); the tool surface, schemas and
   output shapes are otherwise unchanged (ADR-0004 stands, names adapted).
5. **The PyPI distribution `hermes-strava-mcp` is superseded**: 0.1.0 stays
   published as a historical artifact, no new versions. The `src/strava_mcp`
   package and the `uvx` launch path are removed.

## Security notes

- The plugin never holds a token: no `Authorization` header is ever built in
  plugin code; Hermes attaches the bearer only for `www.strava.com`.
- No local token cache, no state directory — nothing to leak outside the
  profile's `auth.json`, which Hermes protects as it does all profile secrets.
- Client credentials are read by `hermes auth add` from the profile's secret
  scope; the plugin declares them as `optional_env` (needed at sign-in time,
  not at load time).
- Read-only by construction: every call is a GET through the credentialed
  request API.

## Consequences

- Positive: catalog rule 11 satisfied by construction; profile-scoped
  credentials; rotation/revocation handled by Hermes (dead grants retired;
  `invalid_grant` maps to re-sign-in copy); no subprocess, no unversioned
  launch, no PyPI release coupling; in-process tools.
- Negative: Hermes-coupled by design (the review explicitly wants this);
  standalone non-Hermes use of the old package ends (frozen at 0.1.0).
- Follow-ups: deprecate `hermes-strava-mcp` 0.1.0 on PyPI; watch the announced
  `api-v3.strava.com` base-URL migration (2027-01-04) — if `www.strava.com`
  stops serving `/api/v3`, add the new host to the `oauth:` entry's `hosts`
  and switch `STRAVA_API_BASE` in `strava_client.py`.

## Alternatives considered

- **Stay portable, pin `uvx hermes-strava-mcp==X.Y.Z`**: fixes review point 1
  but not point 2 — portable packages structurally cannot use Hermes-managed
  OAuth (no `oauth:` seam; the credentialed API is in-process). The reviewer's
  instruction ("use Hermes-managed OAuth ... instead") rules this out.
- **Open an issue asking for an `oauth:` seam for portable packages** (the
  option flagged in the PR description): slower, depends on upstream, and the
  native route already exists and is what the reviewer named.
- **Self-managed tokens but in a Hermes-visible store**: would still violate
  rule 11's letter ("never refreshes, rotates or writes OAuth tokens" outside
  Hermes routes) — rejected.