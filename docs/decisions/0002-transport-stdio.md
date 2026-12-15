# ADR-0002: MCP transport — stdio only for v1

- Status: accepted — superseded by ADR-0007 (2026-12-15): no MCP server, no
  stdio transport; the tools are in-process native Hermes tools.
- Date: 2026-12-11

## Context

Hermes connects MCP servers either by spawning a stdio subprocess (`mcp_servers`
`command:`/`args:`, portable-package `mcp.json`) or via URL (streamable HTTP).
Portable Agent Plugins v1 supports stdio and streamable-http entries.

## Decision

Implement **stdio only** for milestone 1.

## Rationale

- Zero network exposure, no transport-level auth, simplest possible failure mode.
- Matches how Hermes launches local servers and how the plugin will ship.
- The tool layer is transport-agnostic; adding streamable-http later is additive
  (`MCPServer.run(transport="streamable-http")`), not a redesign.

## Consequences

- No remote/shared deployments in v1.
- Server lifecycle = Hermes subprocess lifecycle; state lives in the local token
  cache file only.