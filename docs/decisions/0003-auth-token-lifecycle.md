# ADR-0003: Authentication model — env bootstrap + rotating local token cache

- Status: accepted — **superseded by ADR-0007 (2026-12-15):**
  catalog review required Hermes-managed OAuth; the self-managed token
  lifecycle (env bootstrap + rotating local cache) is removed. Kept for
  history; the Strava OAuth facts in its Context section still hold.
- Date: 2026-12-11

## Context

Strava OAuth facts (verified, see `docs/api-notes.md`):

- Access tokens expire after 6 hours.
- Refresh tokens **rotate on every successful token request**; the previous refresh
  token is invalidated immediately. Persisting only the bootstrap refresh token would
  break the integration after the first refresh.
- Rate limits are per application; token refreshes do not count against API limits
  but failed authorization requires manual re-consent.

The server must never require the user to hand-edit tokens, and must never store
secrets in the repository.

## Decision

1. Credentials arrive via environment variables: `STRAVA_CLIENT_ID`,
   `STRAVA_CLIENT_SECRET`, and optionally `STRAVA_REFRESH_TOKEN` (bootstrap only).
2. The server caches `{access_token, expires_at, refresh_token, updated_at}` in a
   local state file (`tokens.json`, `0600` where supported) under
   `%LOCALAPPDATA%\strava-mcp` / `~/.config/strava-mcp`, overridable with
   `STRAVA_MCP_STATE_DIR`.
3. Refresh proactively when the access token has < 5 minutes left; on `401` from any
   API call, force-refresh and retry exactly once.
4. After every successful refresh, persist the **new** refresh token from the response.
5. `invalid_grant` from Strava maps to an actionable error: the refresh token was
   revoked or expired → re-run the one-time browser authorization (documented in
   `docs/development.md`).

## Security notes

- The state file is git-ignored; it contains live secrets protected only by OS file
  permissions. Acceptable for a single-user desktop tool; a keyring backend is a
  possible future improvement.
- Secrets are never printed to logs or included in exception text.
- Hermes portable packages must forward env vars via `${VAR}` passthrough, never
  literal values in `mcp.json` (see ADR-0005).

## Alternatives considered

- **Hermes `oauth:` plugin route** (Hermes stores/refreshes the token itself):
  attractive long-term, but couples the server to Hermes and complicates standalone
  testing. The MCP server staying credential-self-managed keeps it client-agnostic.
  Revisit if catalog review prefers it.
- **Keyring/OS vault storage**: better secrecy, more platform code and failure modes;
  deferred.