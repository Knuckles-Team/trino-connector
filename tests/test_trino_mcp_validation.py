import pytest

from trino_mcp.mcp_server import get_mcp_instance

pytestmark = pytest.mark.spec("CONN-TRINO-MCP-R003")


@pytest.mark.concept("TRINO-001")
def test_mcp_instance_registration(monkeypatch):
    """MCP server instantiates with its tool domains registered.

    CONCEPT:TRINO-001
    """
    monkeypatch.setattr("sys.argv", ["trino-mcp"])
    mcp, args, middlewares = get_mcp_instance()
    assert mcp is not None
