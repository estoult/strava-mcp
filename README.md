# strava-mcp

> PyPI distribution name: **`hermes-strava-mcp`** (the `strava-mcp` name is taken on
> PyPI by an unrelated project). The import package remains `strava_mcp`; the GitHub
> repository stays `estoult/strava-mcp`.

A standalone [Model Context Protocol](https://modelcontextprotocol.io) server that exposes
Strava athlete data through a small set of **read-only, LLM-friendly tools**.

Designed to be packaged as a portable **Hermes Agent plugin** (Agent Plugins v1 format),
but it is plain MCP over stdio and works with any MCP-compatible client.

> **Status:** early development. See [`docs/STATUS.md`](docs/STATUS.md) for the current
> milestone state and [`docs/architecture.md`](docs/architecture.md) for the design.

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

Planned packaging: a portable Agent Plugins v1 directory (`plugin.json` + `mcp.json` +
`skills/`) installable with `hermes plugins install estoult/strava-mcp`, forwarding
credentials via `${VAR}` env passthrough. Details in
[`docs/decisions/0005-packaging.md`](docs/decisions/0005-packaging.md).

## License

MIT — see [LICENSE](LICENSE).