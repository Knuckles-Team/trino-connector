"""The sql-mcp boundary: trino-connector owns the Trino-specific surface only.

sql-mcp stays the generic SQL connector; this lane owns the Trino distributed
query lifecycle (query ids, cursor pagination, cluster/node info, the
statement-class guard) and must not re-implement or shadow a generic
``sql_*`` tool namespace. The registered inventory is pinned here so a
duplicate generic surface fails the build instead of shipping.
"""

from pathlib import Path

import pytest

pytestmark = pytest.mark.spec("CONN-TRINO-CONNECTOR-R011")


TRINO_OWNED_SURFACE = {
    # Catalog browse (Trino-specific system.metadata / information_schema)
    "trino_list_catalogs",
    "trino_list_schemas",
    "trino_list_tables",
    "trino_describe_table",
    "trino_show_stats",
    # Distributed query lifecycle (Trino query ids and cursor protocol)
    "trino_run_query",
    "trino_query_status",
    "trino_cancel_query",
    "trino_run_statement",
    # Cluster and node information (Trino-specific runtime tables)
    "trino_server_info",
    "trino_list_nodes",
    "trino_cluster_summary",
}


async def _tool_names(server):
    from fastmcp import Client

    async with Client(server) as client:
        return {tool.name for tool in await client.list_tools()}


@pytest.mark.concept("TRINO-002")
async def test_no_generic_sql_tools_are_registered(trino_tool_server):
    server, _ = trino_tool_server
    names = await _tool_names(server)
    for name in names:
        assert not name.startswith("sql_"), (
            f"{name} belongs to sql-mcp's generic surface, not trino-connector"
        )
        assert not name.startswith("execute_"), (
            f"{name} duplicates a generic execution surface"
        )


@pytest.mark.concept("TRINO-002")
async def test_registered_surface_is_exactly_trino_owned(trino_tool_server):
    server, _ = trino_tool_server
    names = await _tool_names(server)
    assert names == TRINO_OWNED_SURFACE


@pytest.mark.concept("TRINO-002")
def test_package_never_imports_sql_mcp():
    """The boundary is structural: no sql_mcp import anywhere in the package."""
    package_root = Path(__file__).resolve().parents[1] / "trino_connector"
    offenders = []
    for path in sorted(package_root.rglob("*.py")):
        source = path.read_text(encoding="utf-8")
        if "sql_mcp" in source or "import sql_mcp" in source:
            offenders.append(str(path.relative_to(package_root)))
    assert offenders == [], f"sql_mcp imports found: {offenders}"


@pytest.mark.concept("TRINO-002")
def test_boundary_is_recorded_in_readme_and_spec_tree():
    repo_root = Path(__file__).resolve().parents[1]
    readme = (repo_root / "README.md").read_text(encoding="utf-8")
    assert "sql-mcp" in readme and "boundary" in readme.lower()
    requirements = (
        repo_root / "specs" / "trino-connector" / "requirements.md"
    ).read_text(encoding="utf-8")
    assert "CONN-TRINO-CONNECTOR-R011" in requirements
    assert "sql-mcp" in requirements


@pytest.mark.concept("TRINO-002")
async def test_every_tool_is_trino_prefixed_and_typed(trino_tool_server):
    server, _ = trino_tool_server
    from fastmcp import Client

    async with Client(server) as client:
        tools = {tool.name: tool for tool in await client.list_tools()}
    for name, tool in tools.items():
        assert name.startswith("trino_"), f"{name} is not Trino-namespaced"
        assert tool.description, f"{name} has no description"
        assert tool.meta or tool.tags, f"{name} carries no domain tag"
