"""Shared fixtures: a Trino client on a scripted mock transport, no network."""

import httpx
import pytest

from trino_connector.api import ApiClientTrino

TRINO_BASE_URL = "https://trino.test.invalid"
TRINO_TEST_USER = "lane-test"


def statement_page(
    *,
    query_id: str = "20261208_000000_00001_abcd1",
    state: str = "RUNNING",
    next_uri: str | None = None,
    columns: list | None = None,
    data: list | None = None,
    error: dict | None = None,
    update_type: str | None = None,
    update_count: int | None = None,
) -> dict:
    """One /v1/statement protocol page, shaped like the live Trino 476 replies."""
    page: dict = {"id": query_id, "stats": {"state": state}, "warnings": []}
    if next_uri:
        page["nextUri"] = next_uri
    if columns is not None:
        page["columns"] = [
            {"name": name, "type": "varchar", "typeSignature": {"type": "varchar"}}
            for name in columns
        ]
    if data is not None:
        page["data"] = data
    if error is not None:
        page["error"] = error
    if update_type is not None:
        page["updateType"] = update_type
    if update_count is not None:
        page["updateCount"] = update_count
    return page


@pytest.fixture
def trino_client_factory():
    """Build ApiClientTrino instances over httpx.MockTransport; no sockets."""
    clients = []

    def create(handler, *, base_url=TRINO_BASE_URL, trino_user=TRINO_TEST_USER):
        client = ApiClientTrino(
            base_url,
            httpx.Auth(),
            trino_user=trino_user,
            transport=httpx.MockTransport(handler),
        )
        clients.append(client)
        return client

    yield create
    for client in clients:
        client.close()


@pytest.fixture
def trino_tool_server(monkeypatch):
    """A real MCP server whose get_client resolves to a mock-transport client.

    Exercises the full MCP stack (schema validation, Depends injection,
    dispatch) with no network: the SDK's own auth resolution runs, but the
    vendor client factory is swapped for one bound to an httpx.MockTransport
    whose handler the test controls through ``state["handler"]``.
    """
    from scion_sdk.connector import build_server

    import trino_connector.auth as auth_module

    state = {"handler": None, "clients": []}

    def handler(request):
        if state["handler"] is None:
            raise AssertionError("test did not configure a transport handler")
        return state["handler"](request)

    def client_factory(
        *, base_url, auth, tls_profile=None, allow_plaintext=False, trino_user=""
    ):
        client = ApiClientTrino(
            base_url,
            auth,
            trino_user=trino_user,
            transport=httpx.MockTransport(handler),
        )
        state["clients"].append(client)
        return client

    monkeypatch.setattr(auth_module, "load_config", lambda: None)
    monkeypatch.setattr(auth_module, "ApiClientTrino", client_factory)
    monkeypatch.setenv("TRINO_CONNECTOR_BASE_URL", TRINO_BASE_URL)
    monkeypatch.setenv("TRINO_CONNECTOR_USER", TRINO_TEST_USER)
    monkeypatch.setenv("TRINO_CONNECTOR_TOKEN_REF", "env://TRINO_TEST_TOKEN")
    monkeypatch.setenv("TRINO_TEST_TOKEN", "test-token")
    monkeypatch.setenv("ENABLE_DELEGATION", "false")
    monkeypatch.setenv("TRINO_CONNECTOR_ALLOW_WRITES", "false")
    monkeypatch.setattr("sys.argv", ["trino-connector"])
    auth_module.close_client()
    _, server = build_server("trino_connector", command_args=["--transport", "stdio"])
    yield server, state
    auth_module.close_client()
    for client in state["clients"]:
        client.close()


async def call_tool(server, name: str, arguments: dict):
    """Invoke one tool through a real in-memory MCP session."""
    from fastmcp import Client

    async with Client(server) as client:
        result = await client.call_tool(name, arguments)
    return result


def result_payload(result):
    """The structured payload of a CallToolResult (dict for dict-returning tools)."""
    assert result.data is not None, f"no structured payload: {result!r}"
    return result.data
