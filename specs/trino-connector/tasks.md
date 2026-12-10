# CONN-TRINO-CONNECTOR — Implementation tasks

Governing specification: [spec.md](spec.md). Rows: [requirements.md](requirements.md).

Tasks are ordered producer-first: the credential, transport, and classifier producers
land before the tools that consume them. A `[P]` marker means the task is independent
of the other `[P]` tasks at the same position and may run in parallel. Every task
names its row and the bound test that proves it.

- [ ] T001 [P] [US1] CONN-TRINO-CONNECTOR-R001 Resolve credential references server-side in trino_connector/auth.py at client construction; tests/test_auth.py::test_client_resolves_reference_and_cleans_up must observe reference resolution and resource cleanup.
- [ ] T002 [P] [US1] CONN-TRINO-CONNECTOR-R002 Enforce origin, TLS, deadline, redirect, and response-size limits in trino_connector/api/api_client_base.py; tests/test_api_wrapper.py::test_oversized_response_rejected plus the file's suite must exercise rejected origins, redirects, deadlines, and oversized responses through the real client.
- [ ] T003 [P] [US2] CONN-TRINO-CONNECTOR-R008 Classify every statement READ, WRITE, DDL, or ADMIN, failing closed, in trino_connector/statement_guard.py; tests/test_statement_guard.py::test_rejected_statements must run the adversarial corpus of comments, literals, quoted identifiers, multi-statement strings, and EXPLAIN and CTAS variants.
- [ ] T004 [P] [US1] CONN-TRINO-CONNECTOR-R013 Reject retired agent_utilities imports and the retired MCP_TOOL_MODE setting statically; tests/test_negative_stale_imports.py::test_stale_import_is_detected must flag a synthetic stale fixture and pass this repository.
- [ ] T005 [US1] CONN-TRINO-CONNECTOR-R003 Register the twelve typed tools through the SDK server factory and trino_connector/mcp_server.py; tests/test_trino_connector_validation.py::test_mcp_instance_registration must construct the production server without executing external operations.
- [ ] T006 [P] [US1] CONN-TRINO-CONNECTOR-R005 Map authorized source observations to typed changes in trino_connector/kg_ingest.py; tests/test_kg_ingest.py::test_ingest_maps_record_and_uses_submit must observe typed changes at the submission boundary.
- [ ] T007 [US1] CONN-TRINO-CONNECTOR-R012 Keep every credential server-side; tests/test_credential_boundary.py::test_no_credential_like_parameter_in_any_tool must walk every registered tool schema and assert no credential-like parameter exists.
- [ ] T008 [US1] CONN-TRINO-CONNECTOR-R011 Hold the Trino-specific surface and no generic SQL surface; tests/test_sql_mcp_boundary.py::test_registered_surface_is_exactly_trino_owned must assert the inventory, the absent sql_mcp import, and the boundary statement in the README and this spec tree.
- [ ] T009 [US2] CONN-TRINO-CONNECTOR-R006 Serve the read-only catalog, schema, table, column, and statistics browse with validated identifiers; tests/test_trino_catalog_tools.py::test_identifiers_rejected_before_any_request must cover every browse operation through a mocked transport.
- [ ] T010 [US2] CONN-TRINO-CONNECTOR-R007 Serve the read-query lifecycle: cursor polling, row cap, deadline, status, and confirm-gated cancel; tests/test_trino_query_tools.py::test_run_query_polls_cursor_to_terminal must cover submit, polling, truncation, expiry, error paths, status, and cancel through a mocked transport.
- [ ] T011 [US2] CONN-TRINO-CONNECTOR-R009 Gate WRITE and DDL behind confirm=true plus the server-side TRINO_CONNECTOR_ALLOW_WRITES switch; tests/test_write_gate.py::test_write_without_confirm_is_rejected must cover the confirm and switch matrix and the absence of any per-call override.
- [ ] T012 [US3] CONN-TRINO-CONNECTOR-R010 Serve the read-only server info, node census, and cluster summary; tests/test_trino_cluster_tools.py::test_cluster_summary_composes_info_nodes_and_census must cover each operation through a mocked transport.
- [ ] T013 [US1] CONN-TRINO-CONNECTOR-R004 Publish packaged prompts, skills, ontology, and the manifest through the served server; scripts/generate_tool_schemas.py::generate with --check must validate the live tool contracts and the packaged content inventory.
