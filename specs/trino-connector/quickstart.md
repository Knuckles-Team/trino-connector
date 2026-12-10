# CONN-TRINO-CONNECTOR — Quickstart

How to run the served proof for the served behaviour rows (CONN-TRINO-CONNECTOR-R003,
CONN-TRINO-CONNECTOR-R004, CONN-TRINO-CONNECTOR-R006, CONN-TRINO-CONNECTOR-R007, CONN-TRINO-CONNECTOR-R010,
CONN-TRINO-CONNECTOR-R011, CONN-TRINO-CONNECTOR-R014). Every command runs over a mocked transport or the live tool
list; no command writes to an engine.

1. Install the package into a virtualenv: `uv pip install -e .` (or `pip install -e .`).
2. Run the served-surface proofs: `python -m pytest tests/test_trino_connector_validation.py tests/test_trino_catalog_tools.py tests/test_trino_query_tools.py tests/test_trino_cluster_tools.py tests/test_sql_mcp_boundary.py tests/test_auth_modes.py -q`.
3. Validate the live tool contracts and the packaged content inventory without vendor calls: `python scripts/generate_tool_schemas.py --check`.
4. Serve locally: the `trino-connector` console script starts the SDK server from the connector entry; list tools over MCP to observe the twelve typed tools.

Scenario: with `TRINO_CONNECTOR_BASE_URL` and `TRINO_CONNECTOR_USER` set server-side, a caller
lists catalogs, runs a SELECT through the read-query tool, and submits a WRITE
through the statement tool. The read completes inside the row and deadline envelope;
the write is refused unless the call carries `confirm=true` and the server-side
write switch is enabled.
