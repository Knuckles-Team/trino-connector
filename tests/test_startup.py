import importlib

import pytest


@pytest.mark.concept("TRINO-001")
def test_mcp_server_module_importable():
    """MCP server module imports cleanly at startup. CONCEPT:TRINO-001"""
    assert importlib.import_module("trino_connector.mcp_server") is not None
