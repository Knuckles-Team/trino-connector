# trino-connector — Concept Overview

> **Category**: Integration | **Ecosystem Role**: MCP Server
> Built on [`scion-sdk`](https://github.com/Knuckles-Team/scion-sdk).

## Description

`trino-connector` wraps the Trino HTTP query engine as typed MCP tools: catalog
browse, the distributed-query lifecycle (bounded reads, status, cancel),
gated WRITE/DDL submission behind a statement-classifier guard, and
cluster/node information. The fleet's generic SQL surface stays with
`sql-mcp`; this package owns the Trino-specific behavior only.

## Architecture

This project follows the standardized agent-package pattern:

- **Modular Design**: split into `api/` (bounded transport and the Trino
  statement-API client) and `mcp/` (one typed tool per operation) for cleaner
  organization.
- **Tool Registration**: the consolidated `register_trino_tools` module is
  registered through the SDK tool surface and togglable with the
  `TRINO_TOOLTOOL` environment flag (registered by default).
- **Write Guard**: `trino_connector/statement_guard.py` classifies every statement
  READ / WRITE / DDL / ADMIN and fails closed; writes require both
  `confirm=true` and the server-side `TRINO_CONNECTOR_ALLOW_WRITES` switch.

## Concept Registry

This project implements or inherits the following ecosystem concepts:

| Concept ID | Description | Source |
|:-----------|:------------|:-------|
| ECO-4.1 | MCP & Universal Skills | `agent-utilities` (inherited) |
| TRINO-001 | Statement Guard and Write Gate | `trino-connector` (see [concepts.md](concepts.md)) |
| TRINO-002 | Catalog Browse | `trino-connector` (see [concepts.md](concepts.md)) |
| TRINO-003 | Query Lifecycle | `trino-connector` (see [concepts.md](concepts.md)) |
| TRINO-004 | Cluster Information | `trino-connector` (see [concepts.md](concepts.md)) |
| TRINO-005 | Credential Boundary | `trino-connector` (see [concepts.md](concepts.md)) |

> 📖 **Full Registry**: See [`agent-utilities/docs/overview.md`](https://github.com/Knuckles-Team/agent-utilities/blob/main/docs/overview.md) for the complete 5-Pillar concept index.
