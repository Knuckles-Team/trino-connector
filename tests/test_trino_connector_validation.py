import pytest
from scion_sdk.connector import build_server
from scion_sdk.mcp.tool_surface import registered_tools

pytestmark = pytest.mark.spec("CONN-TRINO-CONNECTOR-R003")

#: The twelve typed tools the connector serves (one per Trino operation).
TRINO_TOOLS = {
    "trino_cancel_query",
    "trino_cluster_summary",
    "trino_describe_table",
    "trino_list_catalogs",
    "trino_list_nodes",
    "trino_list_schemas",
    "trino_list_tables",
    "trino_query_status",
    "trino_run_query",
    "trino_run_statement",
    "trino_server_info",
    "trino_show_stats",
}


@pytest.mark.concept("TRINO-001")
def test_mcp_instance_registration(monkeypatch):
    """MCP server instantiates with its tool domains registered.

    CONCEPT:TRINO-001
    """
    monkeypatch.setattr("sys.argv", ["trino-connector"])
    _, mcp = build_server("trino_connector", command_args=["--transport", "stdio"])
    assert mcp is not None
    assert TRINO_TOOLS <= set(registered_tools(mcp))
