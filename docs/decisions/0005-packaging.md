# ADR-0005: Packaging — portable Agent Plugins v1 package (final form TBD on runner)

- Status: superseded by ADR-0007 (2026-12-15): catalog review required
  Hermes-managed OAuth, which portable packages cannot use — the repo is now
  a native plugin (flat root). The PyPI distribution `hermes-strava-mcp` is
  frozen at 0.1.0.
- Date: 2026-12-11

## Context

Hermes Marketplace plugins are installed from catalog entries that pin a repo SHA;
the underlying artifact can be a native `plugin.yaml` plugin or a **portable Agent
Plugins v1 package**: a directory with `plugin.json`, optional `skills/`, and
optional `mcp.json` declaring stdio/streamable-http MCP servers. Hermes validates
these with `hermes plugins validate`. Catalog rules require a public repo, exact SHA
pins, and truthful capability declarations.

## Decision (proposal)

Ship the deliverable as a portable Agent Plugins v1 package inside this repo
(`plugin/` directory), because it is the format the Marketplace/catalog examples use
for "bundled stdio MCP server + skill" plugins (e.g. the touchdesigner/snyk entries):

```
plugin/
├── plugin.json          # manifest (name, version, description)
├── mcp.json             # stdio server declaration, env via ${VAR} passthrough
└── skills/strava/
    ├── SKILL.md         # usage guidance for the agent
    └── references/      # rate limits, error recovery notes
```

`mcp.json` will forward `STRAVA_CLIENT_ID`, `STRAVA_CLIENT_SECRET`,
`STRAVA_REFRESH_TOKEN`, `STRAVA_MCP_STATE_DIR` as `"${NAME}"` passthrough entries —
values come from the user's shell/`.env`, never literals in the package.

## Open decision: the launch runner

The `mcp.json` server `command` must exist on the target machine. Options:

| Option | Pros | Cons |
| --- | --- | --- |
| `uvx strava-mcp` after PyPI publish | One-liner install, Hermes-documented pattern for Python servers | Requires PyPI publishing + `uv` installed on target |
| Documented venv + absolute interpreter path in setup skill | No publish needed | Fragile across machines, manual setup |
| `npx`-based wrapper | — | Would force a Node reimplementation (rejected by ADR-0001) |

**Proposal:** target `uvx strava-mcp` (publish to PyPI as a follow-up milestone) and
have the bundled skill's setup instructions handle `uv` installation. Needs @kurisu's
input and the user's OK on PyPI publishing.

## Consequences

- `plugin/` stays out of the Python package build; it references the published
  artifact, not the source tree.
- Catalog submission (PR to `NousResearch/hermes-agent` `plugin-catalog/`) happens
  after milestone 1 verification and requires the repo to be public — user decision.