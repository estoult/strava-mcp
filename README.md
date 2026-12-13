# strava-mcp

> PyPI distribution name: **`hermes-strava-mcp`** (the `strava-mcp` name is taken on
> PyPI by an unrelated project). The import package remains `strava_mcp`; the GitHub
> repository stays `estoult/strava-mcp`.

A standalone [Model Context Protocol](https://modelcontextprotocol.io) server that exposes
Strava athlete data through a small set of **read-only, LLM-friendly tools**.

Designed to be packaged as a portable **Hermes Agent plugin** (Agent Plugins v1 format),
but it is plain MCP over stdio and works with any MCP-compatible client.

> **Status:** milestone 1 complete — published to PyPI as **`hermes-strava-mcp` 0.1.0**
> and packaged as a portable Hermes plugin. See [`docs/STATUS.md`](docs/STATUS.md) for
> the milestone state and [`docs/architecture.md`](docs/architecture.md) for the design.

## Features (MVP)

| Tool | Description |
| --- | --- |
| `get_athlete_profile` | The authenticated athlete's profile |
| `get_athlete_stats` | Year-to-date and all-time training totals |
| `list_activities` | Recent activities with date/type filters and pagination |
| `get_activity` | Full details for one activity |
| `get_activity_streams` | Per-stream summary statistics and downsampled series |

All tools are read-only. Write capabilities (uploads, coaching plans) are out of scope
for the first milestone.

Cross-athlete data — other athletes' profiles, friends lists, name→id lookup — is
**not available**: the Strava API exposes nothing beyond the authenticated athlete
(verified live 2026-12-13; decision and evidence in
[`docs/decisions/0006-cross-athlete-lookup.md`](docs/decisions/0006-cross-athlete-lookup.md)).

## Security model

- **No credentials in the repository.** Configuration comes from environment variables.
- OAuth access tokens (6 h lifetime) are refreshed automatically via the refresh-token
  flow. Strava rotates the refresh token on every refresh; the new one is persisted to a
  local state file (`%LOCALAPPDATA%\strava-mcp\tokens.json` on Windows,
  `~/.config/strava-mcp/tokens.json` elsewhere) with restrictive permissions.
- Secrets are never logged or echoed in tool output or error messages.
- The server respects Strava rate limits and surfaces clear errors on `429`/`401`.

## Configuration

| Environment variable | Required | Purpose |
| --- | --- | --- |
| `STRAVA_CLIENT_ID` | yes | Strava API application client ID |
| `STRAVA_CLIENT_SECRET` | yes | Strava API application client secret |
| `STRAVA_REFRESH_TOKEN` | bootstrap | Initial refresh token (only needed until the first successful refresh) |
| `STRAVA_MCP_STATE_DIR` | no | Override the local token-cache directory |

Initial authorization (one-time, browser): see [`docs/development.md`](docs/development.md).

## Quick start (development)

```bash
python -m venv .venv
.venv/bin/pip install -e .
export STRAVA_CLIENT_ID=... STRAVA_CLIENT_SECRET=*** STRAVA_REFRESH_TOKEN=***
hermes-strava-mcp  # serves MCP over stdio
```

Run the test suite (no live credentials needed):

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

## Hermes integration

This repository ships a portable **Agent Plugins v1** package in [`plugin/`](plugin/)
(`plugin.json` + `mcp.json` + `skills/strava/`). Install it from Git:

```bash
hermes plugins install estoult/strava-mcp/plugin
```

or in Hermes Desktop: **Capabilities → Plugins → Install from Git**, entering
`estoult/strava-mcp/plugin` (the *Pin to commit* field takes a full 40-character SHA).

The MCP server itself runs from PyPI via `uvx hermes-strava-mcp`, so no local checkout
of this repository is needed at runtime. Set `STRAVA_CLIENT_ID` and
`STRAVA_CLIENT_SECRET` (from your own Strava API application at
<https://www.strava.com/settings/api>) in the plugin's settings page or your Hermes
profile `.env`; they are forwarded to the server through `${VAR}` passthrough.
Optionally provide an existing `STRAVA_REFRESH_TOKEN` to skip the one-time browser
authorization. Design details in
[`docs/decisions/0005-packaging.md`](docs/decisions/0005-packaging.md).

## License

MIT — see [LICENSE](LICENSE).