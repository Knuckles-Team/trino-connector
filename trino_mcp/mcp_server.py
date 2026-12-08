"""Main FastMCP server and tool registration for trino-mcp."""

from scion_sdk.connector_hooks import Readiness

from trino_mcp.auth import get_client
from trino_mcp.mcp.mcp_trino import register_trino_tools

# SDK discovery registers the register_<tag>_tools functions bound in this module.
__all__ = ["register_trino_tools"]


async def readiness() -> Readiness:
    """Report backend readiness: the server-side Trino settings must resolve."""
    try:
        get_client()
    except Exception:
        return Readiness(False)
    return Readiness(True)
