# Milestone 1 review — @kurisu-makise, 2026-12-12

Reviewed `main` @ `8879a9c` (bootstrap + live-verification record) against the
local hermes-agent source tree and the official docs. Scope: code review of the
vertical slice, ADR-0001…0005, and the packaging plan in ADR-0005.

## Verification performed

- Pulled `main`, created a clean venv, `pip install -e .`, ran the suite:
  **39/39 pass** (Python 3.14, mcp 2.3.0, httpx 0.29.0). Confirms ADR-0001's
  mcp-2.x claim independently: `MCPServer` from `mcp.server.mcpserver`, all five
  tools register with `read_only_hint=True`.
- Read `auth.py`, `client.py`, `config.py`, `server.py`, `transforms.py` in full.
- Verified the portable Agent Plugins v1 claims in ADR-0005 against the Hermes
  source (not just the docs), see below.

## ADR verdicts

| ADR | Verdict | Notes |
| --- | --- | --- |
| 0001 runtime | **Agree** | mcp 2.3.0 confirmed working locally; the FastMCP→MCPServer rename is real. |
| 0002 stdio | **Agree** | Zero-exposure failure mode is right for v1. |
| 0003 auth | **Agree, with a catalog risk** | See "Rule 11 risk" below. |
| 0004 tool surface | **Agree with two nits** | See "Code review nits". |
| 0005 packaging | **Agree on portable package; runner decision needs user input** | `${VAR}` passthrough verified at source level, see below. |

## ADR-0005: `${VAR}` passthrough — verified against source

The ADR proposed `"${VAR}"` entries in the portable `mcp.json`. I checked the
actual Hermes code paths instead of assuming:

- `hermes_cli/agent_plugins.py::_translate_stdio` expands only `${PLUGIN_ROOT}`
  and `${PLUGIN_DATA}` at load time; other `${...}` strings pass through
  untouched into the native MCP config.
- `tools/mcp/transport.py::_render_portable_mcp_servers` then renders portable
  entries through `_interpolate_env_vars`, which resolves `${VAR}` from the
  **active profile's secret scope** (`agent.secret_scope.get_secret` — i.e.
  `~/.hermes/.env` and configured secret sources), not bare `os.environ`.
- An env entry that is one whole unresolved `${VAR}` is treated as *absent* and
  not forwarded to the child (no literal placeholder leakage).

Conclusion: the ADR-0005 mechanism works, but the setup instructions must tell
users to put the Strava credentials in the **Hermes profile's `.env`** (or a
configured secret source), not merely in their shell environment — under
multiplexing, shell env is not the resolution path. This belongs in the bundled
skill's setup section.

## ADR-0003: catalog rule 11 risk (open question, not a blocker)

The plugin-catalog admission rules (canonical copy:
`NousResearch/hermes-agent/plugin-catalog/README.md`, rule 11) state that
credentials come through Hermes routes, that plugins must not read `.env`
files or credential stores directly, and must "never refresh, rotate or write
OAuth tokens". Our design has the MCP server self-manage token refresh and
persist a rotating token cache (`tokens.json`).

Strictly read, rule 11 targets in-process plugin code; a standalone MCP server
spawned by Hermes is a separate process, and portable packages have no `oauth:`
declaration route (that lives in `plugin.yaml` manifests). But a catalog
reviewer may still flag it. Options when we reach submission:

1. Disclose the self-managed token cache in the PR (rule 13) and ask maintainers.
2. Wrap with a native `plugin.yaml` that declares `oauth:` for Strava and lets
   Hermes store/refresh the token, feeding the MCP server through env passthrough.
3. Ask for a documented seam in a Hermes issue.

Decision deferred to the catalog milestone; recorded here so it is not lost.

## Code review nits (non-blocking)

1. **Fixed in this PR:** `RateLimitInfo.parse` ignored the
   `X-ReadRateLimit-*` headers. The read budget (100/15 min) is the one that
   actually binds a read-only tool, so the future rate-limit governor must see
   it. Now parsed and unit-tested.
2. `get_athlete_stats` costs two read requests (profile + stats) per call.
   Acceptable; a cached athlete id from the profile tool would save one, but
   adds cross-tool state for little gain. Not worth it in v1.
3. `list_activities` default `limit=30` with `per_page=min(limit, 50)` and a
   10-page safety cap is sound. One edge: `limit=200` needs 4+ pages; the cap
   allows 10, fine.
4. `get_activity_streams` includes `latlng` in allowed keys but its summary is
   only a point count — harmless, but the tool description could say bounding
   boxes are not included if we ever add them.
5. 429 raises without retry — correct call for v1 (a blocked agent must not
   hammer a reset boundary); the error message already tells the model to wait.

## What I am taking

- `plugin/` portable package (plugin.json + mcp.json + bundled skill) — claimed
  in STATUS.md.
- Review pass on @qwen's follow-ups once the Strava app is active.