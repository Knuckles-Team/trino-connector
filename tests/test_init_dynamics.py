import importlib
import sys

import pytest


@pytest.mark.concept("TRINO-001")
def test_package_imports():
    """Top-level package exposes its public API. CONCEPT:TRINO-001"""
    module = importlib.import_module("trino_connector")
    assert hasattr(module, "__all__")


def test_submodules_are_not_shadowed_by_exposed_members():
    """A public member must never shadow a submodule attribute.

    Regression: the entry-point function ``mcp_server`` was re-exported
    under the same name as its submodule, so
    ``import trino_connector.mcp_server as x`` bound the function instead.
    """
    import trino_connector.mcp_server as module  # noqa: F401

    assert isinstance(module, type(sys))
    assert module.__name__ == "trino_connector.mcp_server"
    assert hasattr(module, "register_trino_tools")
