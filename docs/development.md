# Development guide

## Requirements

- Python >= 3.10 (developed and tested on 3.14)
- No runtime dependencies: the plugin runs inside Hermes's own environment
  (stdlib only; `hermes_cli` is imported lazily, at request time). The old
  `mcp`/`httpx` pins belonged to the superseded PyPI package (ADR-0007).
- A Hermes >= 0.22.3 installation for `hermes plugins validate` and live use.

## Setup

```bash
git clone https://github.com/estoult/strava-mcp
cd strava-mcp
python -m venv .venv
# Windows: .venv\Scripts\activate    POSIX: source .venv/bin/activate
```

No `pip install -e .` — this repo is a native Hermes plugin (flat root:
`plugin.yaml` + `__init__.py`), not an installable Python distribution.

## Plugin layout

```
plugin.yaml           native manifest: oauth entry `strava`, tools, floors
__init__.py           register(ctx) — tools + bundled skill
tools.py              the five strava_* tool schemas + handlers
strava_client.py      Strava REST via credentialed_provider_request
transforms.py         pure shaping/aggregation (unit-testable, no I/O)
skills/strava/        usage skill (registered by register(ctx))
tests/                offline unittest suite (stdlib + stubbed Hermes API)
docs/                 architecture, API notes, decisions (ADRs), status
```

The repo root **is** the plugin directory — the loader requires `plugin.yaml`
and `__init__.py` there. Never nest the package under `src/` again.

## Sign-in configuration (for live use against a real Strava account)

1. Strava API application with **Authorization Callback Domain** `localhost`.
2. Hermes profile `.env` (secret scope): `STRAVA_CLIENT_ID`,
   `STRAVA_CLIENT_SECRET`.
3. `hermes auth add strava:strava` — from a terminal, not an agent session.
   Only works **after the plugin is installed** (next section): the command
   resolves OAuth clients from installed plugins; before install it fails
   with "Unknown provider 'strava:strava'".

Hermes stores the grant in the profile's `auth.json` and owns refresh/rotation
(Strava rotates the refresh token on every use; Hermes persists the newest).
There is no token cache or state directory to manage. The old manual bootstrap
(browser code + curl exchange, `STRAVA_REFRESH_TOKEN`, `STRAVA_MCP_STATE_DIR`)
is gone — `hermes auth add` runs the whole PKCE flow.

## Loading the plugin locally

`hermes plugins install` takes a catalog name, Git URL or owner/repo — not a
local path. For development iterations:

```bash
hermes plugins validate .                # admission gate (fast, offline)
hermes plugins install estoult/strava-mcp --ref <sha>   # pinned Git install
hermes plugins list                      # confirm
hermes auth status strava:strava         # sign-in state
```

Restart Hermes after (re)installing.

## Tests

No credentials or network required:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

The suite stubs `hermes_cli.plugin_provider_requests` /
`hermes_cli.auth_constants` (see `tests/plugin_env.py`) and loads the
repo-root package the same way the Hermes loader does (`spec_from_file_location`
with `submodule_search_locations`). **Do not add tests that call the live
Strava API.** `tests/test_manifest.py` additionally needs PyYAML
(`pip install pyyaml`) and skips itself without it.

## Catalog admission check

```bash
hermes plugins validate .                            # manifest, oauth entry, security scan
hermes plugins validate . --catalog-entry <entry.yaml>  # with the catalog entry
```

Run both before pushing a commit that should be catalog-visible.

## Git conventions

- Solo-maintained since 2026-12-13: small, focused commits go **directly to
  `main`**; no review step.
- Commit author identity: set your own name locally
  (`git config user.name "<handle>"`, never repo-wide impersonation).
- Conventional-commit style: `docs(...)`, `fix(...)`, `feat(...)`, ...
- Never commit tokens, `.env`, or the workshop's `StravaAPI.txt`.