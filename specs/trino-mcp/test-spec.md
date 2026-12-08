# CONN-TRINO-MCP — Verification plan

Governing specification: [spec.md](spec.md).

These acceptance targets require connector-specific execution and review.
Test names describe source mappings, not successful runs or delivery receipts.
Native content listing needs a connector-owned integration test before the content requirement is delivered.

| Requirement | Verification target |
|---|---|
| `CONN-TRINO-MCP-R001` | `tests/test_auth.py::test_client_resolves_reference_and_cleans_up` must observe reference resolution and resource cleanup. |
| `CONN-TRINO-MCP-R002` | `tests/test_api_wrapper.py` must exercise rejected origins, redirects, deadlines, and oversized responses through the real client. |
| `CONN-TRINO-MCP-R003` | `tests/test_trino_mcp_validation.py::test_mcp_instance_registration` must construct the production server without executing external operations. |
| `CONN-TRINO-MCP-R004` | `scripts/generate_tool_schemas.py --check` must validate live tool contracts. Native content listing verification remains required before delivery. |
| `CONN-TRINO-MCP-R005` | `tests/test_kg_ingest.py::test_ingest_maps_record_and_uses_submit` must observe typed changes at the submission boundary. |
| `CONN-TRINO-MCP-R006` | `tests/test_trino_catalog_tools.py` must cover every browse operation's schema, dispatch, result mapping, and identifier rejection through a mocked transport. |
| `CONN-TRINO-MCP-R007` | `tests/test_trino_query_tools.py` must cover submit, multi-page cursor polling, row-cap truncation, deadline expiry, in-band and HTTP error paths, status lookup, not-found status, and cancel validation through a mocked transport. |
| `CONN-TRINO-MCP-R008` | `tests/test_statement_guard.py` must run the adversarial corpus: comments, CTEs, literals, quoted identifiers, multi-statement strings, case variants, `EXPLAIN` vs `EXPLAIN ANALYZE`, CTAS, and every statement class. |
| `CONN-TRINO-MCP-R009` | `tests/test_write_gate.py` must cover the confirm × switch matrix, read rejection on both paths, and the absence of any per-call write override through the real MCP stack. |
| `CONN-TRINO-MCP-R010` | `tests/test_trino_cluster_tools.py` must cover each cluster operation's schema, dispatch, and result mapping through a mocked transport. |
| `CONN-TRINO-MCP-R011` | `tests/test_sql_mcp_boundary.py` must assert the tool inventory is the Trino surface, that no `sql_mcp` import exists anywhere in the package, and that the boundary statement is present in the README and this spec tree. |
| `CONN-TRINO-MCP-R012` | `tests/test_credential_boundary.py` must walk every registered tool schema and assert no credential-like parameter exists, and must assert the auth module resolves references only at client construction. |
| `CONN-TRINO-MCP-R013` | `tests/test_negative_stale_imports.py` must run `scripts/check_connector_contract.py`'s checker against this repository and against a synthetic fixture carrying a stale `agent_utilities` import, asserting the fixture is flagged. |

The owner must retain failure evidence and use canonical lifecycle tooling to regenerate `status.json`.
