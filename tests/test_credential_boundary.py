"""The credential boundary: no tool parameter can carry a secret (CONN-TRINO-CONNECTOR-R011).

Every registered tool's input schema is walked and scanned for credential-like
parameter names. The Trino access identity and any bearer material resolve
server-side from ``TRINO_CONNECTOR_*`` settings only; the schemas must prove that
no call site can smuggle one in.
"""

import re

import pytest

pytestmark = pytest.mark.spec("CONN-TRINO-CONNECTOR-R012")


CREDENTIAL_LIKE = re.compile(
    r"(token|secret|password|passwd|credential|api[_-]?key|apikey|"
    r"authorization|bearer|cookie|session[_-]?key|private[_-]?key)",
    re.IGNORECASE,
)

EXPECTED_TOOLS = {
    "trino_list_catalogs",
    "trino_list_schemas",
    "trino_list_tables",
    "trino_describe_table",
    "trino_show_stats",
    "trino_run_query",
    "trino_query_status",
    "trino_cancel_query",
    "trino_run_statement",
    "trino_server_info",
    "trino_list_nodes",
    "trino_cluster_summary",
}


async def _tools(server):
    from fastmcp import Client

    async with Client(server) as client:
        return {tool.name: tool for tool in await client.list_tools()}


@pytest.mark.concept("TRINO-005")
async def test_no_credential_like_parameter_in_any_tool(trino_tool_server):
    server, _ = trino_tool_server
    tools = await _tools(server)
    for name, tool in sorted(tools.items()):
        for param in tool.inputSchema.get("properties") or {}:
            assert not CREDENTIAL_LIKE.search(param), (
                f"{name} exposes credential-like parameter {param!r}"
            )


@pytest.mark.concept("TRINO-005")
async def test_no_identity_parameter_in_any_tool(trino_tool_server):
    """The Trino access identity is server-side; no tool takes a user."""
    server, _ = trino_tool_server
    tools = await _tools(server)
    for name, tool in sorted(tools.items()):
        properties = tool.inputSchema.get("properties") or {}
        assert "user" not in properties, f"{name} must not take a user"
        assert "trino_user" not in properties, f"{name} must not take a user"
        assert "base_url" not in properties, f"{name} must not take an endpoint"


@pytest.mark.concept("TRINO-005")
async def test_write_switch_is_not_a_tool_parameter(trino_tool_server):
    server, _ = trino_tool_server
    tools = await _tools(server)
    for name, tool in sorted(tools.items()):
        properties = tool.inputSchema.get("properties") or {}
        for param in properties:
            lowered = param.lower()
            assert "allow" not in lowered or "write" not in lowered, (
                f"{name} exposes the write switch as parameter {param!r}"
            )


@pytest.mark.concept("TRINO-002")
async def test_tool_surface_is_exactly_the_trino_inventory(trino_tool_server):
    server, _ = trino_tool_server
    tools = await _tools(server)
    assert set(tools) == EXPECTED_TOOLS


@pytest.mark.concept("TRINO-002")
async def test_every_tool_schema_is_serializable_and_typed(trino_tool_server):
    import json

    server, _ = trino_tool_server
    tools = await _tools(server)
    for name, tool in sorted(tools.items()):
        schema = tool.inputSchema
        assert schema.get("type") == "object", f"{name} schema is not an object"
        json.dumps(schema)  # must be JSON-serializable for the contract gate
        required = set(schema.get("required") or [])
        assert required <= set(schema.get("properties") or {}), (
            f"{name} requires a parameter it does not declare"
        )
