#!/usr/bin/env python

import importlib
import inspect

__all__: list[str] = []

CORE_MODULES = [
    "trino_connector.api",
    "trino_connector.error_authority",
    "trino_connector.statement_guard",
]

OPTIONAL_MODULES = {
    "trino_connector.mcp_server": "mcp",
}

# Names of this package's submodules: a public member must never shadow one,
# or ``import trino_connector.<submodule> as x`` would bind the member instead.
_PACKAGE_SUBMODULES = {
    name.rsplit(".", 1)[-1]
    for name in CORE_MODULES + list(OPTIONAL_MODULES) + ["trino_connector.mcp"]
}


def _import_module_safely(module_name: str):
    """Try to import a module and return it, or None if not available."""
    try:
        return importlib.import_module(module_name)
    except ImportError:
        return None


def _expose_members(module):
    """Expose public classes and functions from a module into globals and __all__."""
    for name, obj in inspect.getmembers(module):
        if name.startswith("_") or name in _PACKAGE_SUBMODULES:
            continue
        if inspect.isclass(obj) or inspect.isfunction(obj):
            globals()[name] = obj
            __all__.append(name)


for module_name in CORE_MODULES:
    try:
        module = importlib.import_module(module_name)
        _expose_members(module)
    except ImportError:
        pass

for module_name, extra_name in OPTIONAL_MODULES.items():
    module = _import_module_safely(module_name)
    if module is not None:
        _expose_members(module)
        globals()[f"_{extra_name.upper()}_AVAILABLE"] = True
    else:
        globals()[f"_{extra_name.upper()}_AVAILABLE"] = False

__all__.extend(["_MCP_AVAILABLE"])

from scion_sdk.connector import Connector

from trino_connector.mcp_server import readiness

#: The one declared connector identity: the fleet name (SCION-CONNECTOR-CONTROL-R071).
#: The SDK serves it (``scion_sdk.cli:serve``); the tools bind through the
#: ``register_trino_tools`` registrar on ``trino_connector.mcp_server``.
connector = Connector(
    tools="trino_connector.mcp_server",
    instructions=(
        "Trino query-engine connector: catalog browse, bounded read-only "
        "queries with cursor lifecycle, confirm-gated WRITE/DDL submission, "
        "and cluster information."
    ),
    readiness=readiness,
)

__all__.append("connector")
