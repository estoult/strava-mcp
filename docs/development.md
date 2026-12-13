# Development guide

## Requirements

- Python >= 3.10 (developed and tested on 3.14)
- Dependencies: `mcp>=2.0,<3` (note: mcp 2.x renamed `FastMCP` → `MCPServer`,
  import from `mcp.server.mcpserver`), `httpx>=0.27,<1`

## Setup

```bash
git clone https://github.com/estoult/strava-mcp
cd strava-mcp
python -m venv .venv
# Windows: .venv\Scripts\activate    POSIX: source .venv/bin/activate
pip install -e .
```

(If `pip` is unavailable in your environment, any equivalent installer works; the only
runtime deps are `mcp` and `httpx`.)

## Configuration

Create a local `.env` (git-ignored) or export the variables:

```bash
export STRAVA_CLIENT_ID="<your app client id>"
export STRAVA_CLIENT_SECRET="<your a…ret>"
export STRAVA_REFRESH_TOKEN="<bootstrap refresh token>"   # only until first refresh
```

Optional: `STRAVA_MCP_STATE_DIR` to relocate the token cache directory.

### One-time OAuth authorization

If you only have an access token (e.g. copied from the Strava API dashboard), you need
the refresh token instead. To obtain one:

1. Visit `https://www.strava.com/oauth/authorize?client_id=<CLIENT_ID>&response_type=code&redirect_uri=https://localhost/exchange_token&approval_prompt=force&scope=read,activity:read_all`
2. After approving, the browser lands on an unreachable `localhost` URL — copy the
   `code` from the address bar.
3. Exchange it:

```bash
curl -X POST https://www.strava.com/oauth/token \
  -d client_id=<CLIENT_ID> -d client_secret=<SECRET> \
  -d code=<CODE> -d grant_type=authorization_code
```

Use the `refresh_token` from the response as `STRAVA_REFRESH_TOKEN`. The server then
keeps itself refreshed; after the first successful refresh you can drop the env var
(the cached token file takes over).

## Running the server

```bash
hermes-strava-mcp              # stdio MCP server (console script of the
                               # hermes-strava-mcp distribution)
# or
python -m strava_mcp
```

Manual smoke test (JSON-RPC over stdio):

```bash
printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"curl","version":"0"}}}\n' | python -m strava_mcp
```

## Tests

No credentials or network required:

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

Tests use `httpx.MockTransport` for all HTTP interaction. Do not add tests that call
the live Strava API.

## Live smoke check (manual, opt-in)

With credentials configured:

```bash
PYTHONPATH=src python scripts/live_check.py
```

This performs a single `GET /athlete` call and prints a sanitized summary plus the
rate-limit headers. Run it sparingly — every call counts against the app's rate limit.

## Verifying build artifacts (pre-publish)

Before a PyPI release, prove the wheel behaves like the published artifact, not
like the source tree:

```bash
python -m build --wheel
python -m venv /tmp/artifact-check        # fresh venv, no -e install
/tmp/artifact-check/bin/pip install dist/hermes_strava_mcp-*.whl
```

Then run a stdio MCP handshake against the installed console script
(`hermes-strava-mcp`) and list tools.

**Windows pitfall (hit during the 0.1.0 pre-check):** test shells spawned from
a running Hermes session can carry a `PYTHONPATH` pointing at Hermes's own
environment venv. pip then considers `mcp`'s dependencies "already satisfied"
and skips installing them into the test venv, while Python resolves `mcp` from
the foreign site-packages — producing import failures (e.g. missing
`pywintypes`) that look like packaging bugs but are test contamination. Always
scrub `PYTHONPATH`/`PYTHONHOME`/`VIRTUAL_ENV` from the test environment (a
clean venv installs all 82 transitive deps of `mcp 2.3.0` and imports fine).

## Repository layout

```
src/strava_mcp/     server package (config, auth, client, transforms, server, __main__)
tests/              unit tests (unittest + httpx mock transport)
scripts/            manual helpers (live_check.py)
docs/               architecture, API notes, decisions (ADRs), status
plugin/             portable Hermes Agent Plugins v1 package (plugin.json, mcp.json, skills/strava)
```

## Git conventions

- Solo-maintained since 2026-12-13: small, focused commits go **directly to `main`**;
  no review step. (Historical work used feature branches + PRs — that flow is no
  longer required.)
- Commit author identity: set your own name locally
  (`git config user.name "<handle>"`, never repo-wide impersonation).
- Conventional-commit style: `docs(...)`, `fix(...)`, `feat(...)`, ...
- Never commit tokens, `.env`, token caches, or the workshop's `StravaAPI.txt`.