# Connector architecture

The `trino-connector` package owns external-system operations and source mappings.
The [shared connector SDK](https://github.com/Knuckles-Team/scion-sdk) owns reusable runtime contracts.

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

## Source and verification map

| Boundary | Source | Verification target |
|---|---|---|
| MCP entry and tool registration | `trino_connector/mcp_server.py`, `trino_connector/mcp/mcp_trino.py` | `tests/test_trino_connector_validation.py`, `tests/test_sql_mcp_boundary.py` |
| Credentials and TLS | `trino_connector/auth.py` | `tests/test_auth.py`, `tests/test_credential_boundary.py` |
| External requests | `trino_connector/api/api_client_base.py`, `trino_connector/api/api_client_trino.py` | `tests/test_api_wrapper.py`, `tests/test_trino_catalog_tools.py`, `tests/test_trino_query_tools.py` |
| Statement classification and write gate | `trino_connector/statement_guard.py`, `trino_connector/mcp/mcp_trino.py` | `tests/test_statement_guard.py`, `tests/test_write_gate.py` |
| Cluster and node information | `trino_connector/api/api_client_trino.py` | `tests/test_trino_cluster_tools.py` |
| Native content and tool schemas | Package content and `scripts/generate_tool_schemas.py` | Live schema check; native content verification remains pending |
| Source observations | `trino_connector/kg_ingest.py` | `tests/test_kg_ingest.py` |
| Retired-import rejection | `scripts/check_connector_contract.py` | `tests/test_negative_stale_imports.py` |

The [capability specification](https://github.com/Knuckles-Team/trino-connector/blob/main/specs/trino-connector/spec.md)
defines the planned behavior and acceptance targets.
The [delivery dashboard](https://knuckles-team.github.io/trino-connector/spec-delivery/)
shows source-backed records, code mappings, and declared relationships.
Its architecture download preserves the declared spec graph without inferring dependencies from shared code.

The generated source does not prove live service behavior, published artifacts, or deployed operation.
