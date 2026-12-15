# strava-mcp

A **native Hermes Agent plugin** exposing one athlete's Strava data through
five **read-only, LLM-friendly tools**. Hermes manages the Strava OAuth
lifecycle end to end (`hermes auth add strava:strava`); the plugin never holds,
refreshes or stores a token, and never writes to Strava.

> **Status:** converted from the portable uvx-MCP package (PyPI
> `hermes-strava-mcp` 0.1.0, superseded) to a native plugin at catalog review
> request — see
> [`docs/decisions/0007-hermes-managed-oauth.md`](docs/decisions/0007-hermes-managed-oauth.md).
> Milestone state in [`docs/STATUS.md`](docs/STATUS.md), design in
> [`docs/architecture.md`](docs/architecture.md).

## Tools

| Tool | Description |
| --- | --- |
| `strava_get_athlete_profile` | The authenticated athlete's profile |
| `strava_get_athlete_stats` | Year-to-date and all-time training totals |
| `strava_list_activities` | Recent activities with date/type filters and pagination |
| `strava_get_activity` | Full details for one activity |
| `strava_get_activity_streams` | Per-stream summary statistics and downsampled series |

All tools are read-only; nothing is ever uploaded or modified. Write
capabilities are out of scope.

Cross-athlete data — other athletes' profiles, friends lists, name→id lookup —
is **not available**: the Strava API exposes nothing beyond the authenticated
athlete (verified live 2026-12-13;
[ADR-0006](docs/decisions/0006-cross-athlete-lookup.md)).

## Install

Requires Hermes >= 0.22.3 (the `oauth:` route and the credentialed request API
ship together in that release).

Catalog (once admitted): `hermes plugins install strava` — or from Git:

```bash
hermes plugins install estoult/strava-mcp
```

(or in Hermes Desktop: **Capabilities → Plugins → Install from Git**, entering
`estoult/strava-mcp`; the *Pin to commit* field takes a full 40-character SHA.)

## Setup (one-time, per Hermes profile)

1. Create a Strava API application at <https://www.strava.com/settings/api>
   and set its **Authorization Callback Domain** to `localhost`.
2. Put the app's credentials in the Hermes profile's `.env` (secret scope):

   ```
   STRAVA_CLIENT_ID=<app client id>
   STRAVA_CLIENT_SECRET=*** client secret>
   ```

3. Sign in once from a terminal (not from an agent session or cron). The
   plugin must be installed first — `hermes auth add strava:strava` resolves
   the OAuth client from the installed plugin (otherwise: "Unknown
   provider"):

   ```bash
   hermes auth add strava:strava
   ```

   Hermes opens the browser consent (`read` + `activity:read_all`), stores the
   grant in the profile's `auth.json`, and refreshes/rotates it automatically
   from then on (Strava rotates its refresh token on every use; Hermes
   persists the newest one).

Details in [`docs/development.md`](docs/development.md) and
[`skills/strava/SKILL.md`](skills/strava/SKILL.md).

## Security model

- **The plugin never sees a token.** Every API call goes through
  `credentialed_provider_request`; Hermes attaches the bearer only for the
  declared host (`www.strava.com`) and never exposes it to plugin code.
- **Profile-scoped credentials:** the grant lives in the active profile's
  `auth.json` (`plugin_oauth` section) — not a shared state directory.
- **No local token cache, no state directory.** There is nothing outside
  Hermes's own credential store to leak.
- Secrets are never logged or echoed in tool output or error messages.
- Read-only by construction: every call is a GET; Strava rate limits are
  respected, with clear errors on `429`/`401`/`403`.

## Development

```bash
git clone https://github.com/estoult/strava-mcp
cd strava-mcp
python -m venv .venv
.venv/bin/python -m unittest discover -s tests -v   # offline, no credentials
hermes plugins validate .                            # catalog admission gate
```

The test suite is stdlib-only and offline (Hermes' credentialed request API
stubbed; no live Strava calls). Install PyYAML additionally to also run
`tests/test_manifest.py`.

## License

MIT — see [LICENSE](LICENSE).