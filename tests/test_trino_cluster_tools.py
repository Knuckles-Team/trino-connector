"""Cluster and node information tools over the mocked transport (CONN-TRINO-CONNECTOR-R010).

Trino 476 has no anonymous /v1/node or /v1/cluster endpoint (verified live:
/v1/node answers 401, /v1/cluster 404s), so the surface composes /v1/info
with system.runtime.nodes and a query-state census. These tests pin that
composition, the mapping of each source, and the protocol-error paths.
"""

import httpx
import pytest

from tests.conftest import call_tool, result_payload, statement_page

pytestmark = pytest.mark.spec("CONN-TRINO-CONNECTOR-R010")


NODE_ROW = [
    "abc123",
    "http://trino-worker.test.invalid:8080",
    "476",
    True,
    "active",
]


def _info_response():
    return httpx.Response(
        200,
        json={
            "server": "trino-coordinator.test.invalid",
            "nodeVersion": {
                "version": "476",
                "oracleVersion": "",
                "environment": "prod",
            },
            "environment": "prod",
            "coordinator": True,
            "starting": False,
            "uptime": "12:34:56",
        },
    )


def _nodes_page():
    return httpx.Response(
        200,
        json=statement_page(
            state="FINISHED",
            columns=["node_id", "http_uri", "node_version", "coordinator", "state"],
            data=[NODE_ROW],
        ),
    )


def _queries_page(rows):
    return httpx.Response(
        200,
        json=statement_page(state="FINISHED", columns=["query_id", "state"], data=rows),
    )


async def test_server_info_maps_v1_info(trino_tool_server):
    server, state = trino_tool_server

    def respond(request):
        assert request.url.path == "/v1/info"
        assert request.method == "GET"
        return _info_response()

    state["handler"] = respond
    payload = result_payload(await call_tool(server, "trino_server_info", {}))
    assert payload["version"] == "476"
    assert payload["environment"] == "prod"
    assert payload["coordinator"] is True
    assert payload["starting"] is False


async def test_server_info_protocol_error_is_bounded(trino_tool_server):
    server, state = trino_tool_server
    state["handler"] = lambda request: httpx.Response(200, json={"server": "x"})
    payload = result_payload(await call_tool(server, "trino_server_info", {}))
    assert payload["error"]["code"] == "trino_protocol"
    assert "no server identity" in payload["error"]["details"]["message"]


async def test_list_nodes_maps_runtime_nodes(trino_tool_server):
    server, state = trino_tool_server

    def respond(request):
        assert "system.runtime.nodes" in request.content.decode()
        return _nodes_page()

    state["handler"] = respond
    payload = result_payload(await call_tool(server, "trino_list_nodes", {}))
    assert payload["nodes"] == [
        {
            "node_id": "abc123",
            "http_uri": "http://trino-worker.test.invalid:8080",
            "node_version": "476",
            "coordinator": True,
            "state": "active",
        }
    ]


async def test_cluster_summary_composes_info_nodes_and_census(trino_tool_server):
    server, state = trino_tool_server

    def respond(request):
        if request.url.path == "/v1/info":
            return _info_response()
        body = request.content.decode()
        if "system.runtime.nodes" in body:
            return _nodes_page()
        if "system.runtime.queries" in body:
            return _queries_page(
                [
                    ["q1", "RUNNING"],
                    ["q2", "FINISHED"],
                    ["q3", "FINISHED"],
                    ["q4", "QUEUED"],
                ]
            )
        raise AssertionError(f"unexpected request: {body}")

    state["handler"] = respond
    payload = result_payload(await call_tool(server, "trino_cluster_summary", {}))
    assert payload["server"]["version"] == "476"
    assert payload["node_count"] == 1
    assert payload["query_state_counts"] == {
        "FINISHED": 2,
        "QUEUED": 1,
        "RUNNING": 1,
    }
    # RUNNING and QUEUED are active; FINISHED is terminal.
    assert payload["active_queries"] == 2


async def test_cluster_summary_http_error_rendered(trino_tool_server):
    server, state = trino_tool_server

    def respond(request):
        if request.url.path == "/v1/info":
            return httpx.Response(503, json={"message": "server starting"})
        return _nodes_page()

    state["handler"] = respond
    payload = result_payload(await call_tool(server, "trino_cluster_summary", {}))
    assert payload["error"]["code"] == "http_error"
    assert payload["error"]["status"] == 503


async def test_cluster_tools_carry_no_arguments(trino_tool_server):
    """The three cluster tools take no parameters: nothing to inject."""
    server, _ = trino_tool_server
    from fastmcp import Client

    async with Client(server) as client:
        tools = {tool.name: tool for tool in await client.list_tools()}
    for name in ("trino_server_info", "trino_list_nodes", "trino_cluster_summary"):
        properties = tools[name].inputSchema.get("properties") or {}
        assert properties == {}, f"{name} must take no arguments"
