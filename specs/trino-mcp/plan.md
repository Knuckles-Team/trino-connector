# CONN-TRINO-MCP — Design and implementation plan

Governing specification: [spec.md](spec.md).

## Existing system and reuse

The connector reuses the SDK server factory, credential resolver, HTTP client, and typed ingest service.
The connector owns operation arguments, external-system mappings, and package content.

Component: Connector integration
References: [Connector SDK](https://github.com/Knuckles-Team/scion-sdk/tree/main/specs)
Code: ../../trino_mcp/auth.py ../../trino_mcp/api/api_client_base.py ../../trino_mcp/api/api_client_trino.py ../../trino_mcp/statement_guard.py ../../tests/test_auth.py ../../tests/test_api_wrapper.py ../../trino_mcp/mcp_server.py ../../trino_mcp/mcp/mcp_trino.py ../../trino_mcp/kg_ingest.py ../../tests/test_trino_mcp_validation.py ../../tests/test_kg_ingest.py ../../tests/test_statement_guard.py ../../tests/test_write_gate.py ../../scripts/generate_tool_schemas.py

## Architecture

```mermaid
flowchart LR
    Caller[Authorized caller] --> Server[MCP server]
    Server --> Router[Operation router]
    Router --> Client[Connector API client]
    Client --> Vendor[Configured external system]
    Resolver[Credential references and TLS policy] --> Client
    Content[Packaged skills prompts ontology manifest] --> Server
    Source[Authorized source observations] --> Mapper[Connector ingest mapper]
    Mapper --> SDK[Shared connector ingest service]
```

## Interfaces and live integration path

`trino_mcp/__init__.py` declares the one `scion_sdk.connector.Connector`; the console entry point `scion_sdk.cli:serve` resolves and serves it.
The SDK's `build_server` calls `create_mcp_server`, `register_tool_surface`, and the package tool registrars bound on `trino_mcp/mcp_server.py`.
`trino_mcp/mcp/mcp_trino.py` routes the twelve Trino operations through `get_client`, the API client, and the statement guard.
`trino_mcp/statement_guard.py` classifies every statement READ / WRITE / DDL / ADMIN and fails closed on ambiguity.
`trino_mcp/auth.py` resolves references only when a caller requests a client.
`trino_mcp/api/api_client_base.py` enforces transport and response limits before returning external data.
`trino_mcp/kg_ingest.py` maps observations into SDK types and calls the configured service's `submit` method.
The SDK owns engine transport and durable checkpoints.

## Content and contracts

The server serves package prompts, skills, ontology, and `connector_manifest.yml` through native MCP primitives.
The schema generator reads `tools/list` without invoking vendor operations.
It records both input and output schemas. Empty source presets declare no extraction integration.
Native content listing acceptance remains pending until a connector-owned test exercises the production server.

## Dependencies and decisions

No additional capability prerequisite has been established in this starter repository.
The SDK reference records a source dependency; it does not create a cross-repository delivery prerequisite.
Reviewers must add `Depends-on:` declarations only for confirmed prerequisite requirements.
Each source mapping must match the connector's actual external data before ingestion is enabled.

## Quality and release gates

Run `python scripts/check_connector_contract.py . --package trino_mcp`.
Run `python scripts/generate_tool_schemas.py --check` and `python -m pytest tests -q`.
Run the pinned pre-commit and pre-push gates with the approved scanner toolchain.
The published site must pass the shared readiness checks and render canonical spec records.
Source tests do not authorize release, deployment, or external effects.

## Risks and alternatives

Starter operations and mappings require external-system validation before production use.
Missing credentials, rejected source observations, and failed transport checks must propagate as explicit failures.
Duplicating shared SDK or pipeline logic would create conflicting owners.
