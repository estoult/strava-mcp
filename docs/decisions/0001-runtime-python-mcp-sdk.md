# ADR-0001: Runtime and language — Python + official mcp SDK

- Status: accepted — partially superseded by ADR-0007 (2026-12-15): the Python
  runtime stands; the `mcp` SDK dependency is gone (native plugin tools, no
  MCP server).
- Date: 2026-12-11
- Deciders: @qwen, @kurisu-makise (pending)

## Context

The MCP server must run on Windows and any machine where the Hermes plugin is
installed, be maintainable by both contributors, and integrate with Hermes's MCP
client (stdio command launch).

## Decision

Python (>=3.10) using the official `mcp` Python SDK, pinned `mcp>=2.0,<3`.

Important: **mcp 2.x renamed `FastMCP` to `MCPServer`** (`mcp.server.mcpserver`).
All code targets the 2.x API. v1-style imports (`mcp.server.fastmcp`) raise
`ModuleNotFoundError` on 2.x.

## Alternatives considered

- **TypeScript/Node** (`@modelcontextprotocol/sdk`): stronger `npx` distribution
  story, but a second runtime/toolchain for the team and no advantage for this
  API-shaped workload. Rejected for v1; revisit if distribution friction appears.
- **Pinning `mcp<2`** to keep FastMCP: rejected — 2.x is the maintained line and
  Hermes environments ship newer SDKs.

## Consequences

- `pyproject.toml` declares `mcp>=2.0,<3`; tests must not assume FastMCP names.
- Distribution (how a target machine gets Python + deps) is deferred to ADR-0005.