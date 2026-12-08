# CONN-TRINO-MCP — Trino query-engine connector

## Outcome

The connector must expose reviewed external-system operations through one governed integration boundary.
The connector must preserve backend configuration, execution, source, and content contracts.

## Scope and owner

The `trino-mcp` repository owns external-system operations and source mappings.
The shared connector SDK owns reusable transport, authentication, MCP, and ingest contracts.
The shared pipelines repository owns quality gates and delivery rendering.

Component: Connector integration
References: [Connector SDK](https://github.com/Knuckles-Team/scion-sdk/tree/main/specs)
Code: ../../trino_mcp/auth.py ../../trino_mcp/api/api_client_base.py ../../trino_mcp/api/api_client_trino.py ../../trino_mcp/statement_guard.py ../../tests/test_auth.py ../../tests/test_api_wrapper.py ../../trino_mcp/mcp_server.py ../../trino_mcp/mcp/mcp_trino.py ../../trino_mcp/kg_ingest.py ../../tests/test_trino_mcp_validation.py ../../tests/test_kg_ingest.py ../../tests/test_statement_guard.py ../../tests/test_write_gate.py ../../scripts/generate_tool_schemas.py

## Non-goals

This specification grants no service access, credential creation, deployment, or approval exception.
The connector must not implement a graph engine, independent policy authority, or duplicate SDK runtime.

## Why a new spec

The scaffold emits the repository's first capability specification.
No existing specification occurs in this newly generated source tree.
An existing repository must reconcile this capability with its current owner before adopting the generated files.

## Requirements

See [requirements.md](requirements.md), [plan.md](plan.md), and [test-spec.md](test-spec.md).
Existing test references identify verification targets. They do not establish delivery.
