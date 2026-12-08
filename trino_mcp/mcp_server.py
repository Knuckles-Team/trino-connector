import sys
from pathlib import Path

from scion_sdk.config import load_config
from scion_sdk.mcp.content import ConnectorContent
from scion_sdk.mcp.server import create_mcp_server
from scion_sdk.mcp.tool_surface import register_tool_surface

from . import mcp as tool_modules

__version__ = "0.1.0"


def get_mcp_instance(*, command_args=None):
    """Construct one SDK-governed server and its native package content."""
    load_config()
    package_root = Path(__file__).resolve().parent
    args, mcp, middlewares = create_mcp_server(
        name="Trino Mcp",
        version=__version__,
        instructions="Trino query-engine connector: catalog browse, "
        "bounded read-only queries with cursor lifecycle, confirm-gated "
        "WRITE/DDL submission, and cluster information.",
        command_args=command_args,
        content=ConnectorContent(
            connector="trino-mcp",
            package_root=package_root,
            package_version=__version__,
        ),
    )
    register_tool_surface(mcp, service="trino-mcp", tools_module=tool_modules)
    for middleware in middlewares:
        mcp.add_middleware(middleware)
    return mcp, args, middlewares


def build_server(*, command_args=None):
    return get_mcp_instance(command_args=command_args)[0]


def mcp_server():
    mcp, args, _ = get_mcp_instance()
    print("Starting Trino Mcp MCP", file=sys.stderr)
    options = (
        {} if args.transport == "stdio" else {"host": args.host, "port": args.port}
    )
    mcp.run(transport=args.transport, **options)


if __name__ == "__main__":
    mcp_server()
