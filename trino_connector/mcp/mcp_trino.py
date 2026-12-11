"""Typed Trino query-engine tools (CONCEPT:TRINO-002/003/004).

One tool per operation with explicit parameters, following the fleet WRAP
pattern. The statement guard (``trino_connector.statement_guard``) classifies every
submitted statement; ``trino_run_query`` accepts READ statements only and
``trino_run_statement`` submits WRITE/DDL only behind BOTH an explicit
``confirm=true`` and the server-side ``TRINO_CONNECTOR_ALLOW_WRITES`` switch
(CONCEPT:TRINO-001). Row/timeout caps resolve from ``TRINO_CONNECTOR_*`` settings at
call time; no tool parameter carries a credential or identity.

Tools do not take an MCP ``Context``: the logging capability behind
``Context.info`` is deprecated upstream (MCP SEP-2577) and every call would
emit ``MCPDeprecationWarning``; this surface reports state in its results
instead.
"""

from typing import Any

import httpx
from fastmcp import FastMCP
from pydantic import Field
from scion_sdk.config import setting
from scion_sdk.exceptions import RefusalError
from scion_sdk.mcp.concurrency import run_blocking
from scion_sdk.privacy import sanitize_for_persistence

from ..api import TrinoApiError
from ..auth import AuthModeError, get_client
from ..statement_guard import (
    StatementClass,
    StatementGuardError,
    classify_statement,
)

_CATALOG_DESC = "A Trino catalog name (plain identifier, e.g. 'memory')."
_SCHEMA_DESC = "A schema name within the catalog (plain identifier)."
_TABLE_DESC = "A table or view name (plain identifier)."

_CLIENT_ERROR_TYPES = (
    TrinoApiError,
    StatementGuardError,
    AuthModeError,
    RefusalError,
    ValueError,
    httpx.HTTPStatusError,
)


def _bounded_text(value: Any, limit: int = 512) -> str:
    """Sanitize and bound one message before it crosses the MCP boundary."""
    sanitized, _ = sanitize_for_persistence(str(value or ""))
    return str(sanitized).replace("\x00", "")[:limit].strip()


def _render_error(exc: BaseException) -> dict[str, Any]:
    """Classify an expected failure into one bounded, agent-readable error."""
    if isinstance(exc, AuthModeError):
        return {
            "error": {
                "code": exc.code,
                "message": _bounded_text(exc.message, 256),
            }
        }
    if isinstance(exc, TrinoApiError):
        return {
            "error": {
                "code": f"trino_{exc.kind}",
                "kind": exc.kind,
                "details": exc.details,
            }
        }
    if isinstance(exc, StatementGuardError):
        return {"error": {"code": "statement_rejected", "message": _bounded_text(exc)}}
    if isinstance(exc, RefusalError):
        return {"error": {"code": exc.reason, "message": _bounded_text(exc)}}
    if isinstance(exc, httpx.HTTPStatusError):
        return {
            "error": {
                "code": "http_error",
                "status": exc.response.status_code,
                "message": _bounded_text(exc, 256),
            }
        }
    return {"error": {"code": "invalid_request", "message": _bounded_text(exc)}}


def _row_cap() -> int:
    try:
        return max(1, int(setting("TRINO_CONNECTOR_MAX_ROWS", 1000)))
    except (TypeError, ValueError):
        return 1000


def _timeout_cap() -> float:
    try:
        return max(1.0, float(setting("TRINO_CONNECTOR_QUERY_TIMEOUT_S", 60.0)))
    except (TypeError, ValueError):
        return 60.0


def register_trino_tools(mcp: FastMCP):
    """Register the Trino query-engine tool surface."""

    # ------------------------------------------------------------------
    # Catalog browse (CONCEPT:TRINO-002)
    # ------------------------------------------------------------------
    @mcp.tool(tags={"catalog"})
    async def trino_list_catalogs() -> dict:
        """List every catalog this Trino coordinator serves. CONCEPT:TRINO-002"""
        try:
            client = get_client()
            return await run_blocking(client.list_catalogs)
        except _CLIENT_ERROR_TYPES as exc:
            return _render_error(exc)

    @mcp.tool(tags={"catalog"})
    async def trino_list_schemas(
        catalog: str = Field(description=_CATALOG_DESC),
    ) -> dict:
        """List the schemas inside one catalog. CONCEPT:TRINO-002"""
        try:
            client = get_client()
            return await run_blocking(client.list_schemas, catalog)
        except _CLIENT_ERROR_TYPES as exc:
            return _render_error(exc)

    @mcp.tool(tags={"catalog"})
    async def trino_list_tables(
        catalog: str = Field(description=_CATALOG_DESC),
        schema: str = Field(description=_SCHEMA_DESC),
    ) -> dict:
        """List the tables and views of one schema. CONCEPT:TRINO-002"""
        try:
            client = get_client()
            return await run_blocking(client.list_tables, catalog, schema)
        except _CLIENT_ERROR_TYPES as exc:
            return _render_error(exc)

    @mcp.tool(tags={"catalog"})
    async def trino_describe_table(
        catalog: str = Field(description=_CATALOG_DESC),
        schema: str = Field(description=_SCHEMA_DESC),
        table: str = Field(description=_TABLE_DESC),
    ) -> dict:
        """Describe one table's columns from information_schema. CONCEPT:TRINO-002"""
        try:
            client = get_client()
            return await run_blocking(client.describe_table, catalog, schema, table)
        except _CLIENT_ERROR_TYPES as exc:
            return _render_error(exc)

    @mcp.tool(tags={"catalog"})
    async def trino_show_stats(
        catalog: str = Field(description=_CATALOG_DESC),
        schema: str = Field(description=_SCHEMA_DESC),
        table: str = Field(description=_TABLE_DESC),
    ) -> dict:
        """Show the column statistics Trino holds for one table. CONCEPT:TRINO-002"""
        try:
            client = get_client()
            return await run_blocking(client.show_stats, catalog, schema, table)
        except _CLIENT_ERROR_TYPES as exc:
            return _render_error(exc)

    # ------------------------------------------------------------------
    # Query lifecycle (CONCEPT:TRINO-003)
    # ------------------------------------------------------------------
    @mcp.tool(tags={"query"})
    async def trino_run_query(
        statement: str = Field(
            description="One READ statement (SELECT/WITH/SHOW/DESCRIBE/DESC/"
            "EXPLAIN/VALUES/USE). Writes and DDL are rejected here."
        ),
        catalog: str | None = Field(
            default=None, description="Optional default catalog for the statement."
        ),
        schema: str | None = Field(
            default=None, description="Optional default schema for the statement."
        ),
    ) -> dict:
        """Run one read-only statement with a bounded rows/timeout envelope.

        Results are capped by the server-side TRINO_CONNECTOR_MAX_ROWS and
        TRINO_CONNECTOR_QUERY_TIMEOUT_S settings; the envelope reports truncation
        and the query id so a still-running query can be cancelled with
        trino_cancel_query. CONCEPT:TRINO-003
        """
        try:
            statement_class = classify_statement(statement)
        except StatementGuardError as exc:
            return _render_error(exc)
        if statement_class is not StatementClass.READ:
            return {
                "error": {
                    "code": "statement_not_read",
                    "class": statement_class.value,
                    "message": "trino_run_query accepts READ statements only; "
                    "route WRITE/DDL through trino_run_statement (confirm=true "
                    "plus the server write switch).",
                }
            }
        try:
            client = get_client()
            return await run_blocking(
                client.run_query,
                statement,
                catalog=catalog or None,
                schema=schema or None,
                max_rows=_row_cap(),
                timeout_s=_timeout_cap(),
            )
        except _CLIENT_ERROR_TYPES as exc:
            return _render_error(exc)

    @mcp.tool(tags={"query"})
    async def trino_query_status(
        query_id: str = Field(
            description="The Trino query id (e.g. '20261208_040145_00000_yf9b8')."
        ),
    ) -> dict:
        """Report one query's runtime state, timings, and error class.

        Read from system.runtime.queries; the query text itself is not
        returned. CONCEPT:TRINO-003
        """
        try:
            client = get_client()
            return await run_blocking(client.query_status, query_id)
        except _CLIENT_ERROR_TYPES as exc:
            return _render_error(exc)

    @mcp.tool(tags={"query"})
    async def trino_cancel_query(
        query_id: str = Field(
            description="The Trino query id to cancel "
            "(e.g. '20261208_040145_00000_yf9b8')."
        ),
        confirm: bool = Field(
            default=False,
            description="Must be true to cancel; cancellation is lifecycle "
            "management, not a data write.",
        ),
    ) -> dict:
        """Cancel one running query via system.runtime.kill_query. CONCEPT:TRINO-003"""
        if confirm is not True:
            return {
                "error": {
                    "code": "confirm_required",
                    "message": "Set confirm=true to cancel a running query.",
                }
            }
        try:
            client = get_client()
            return await run_blocking(client.cancel_query, query_id)
        except _CLIENT_ERROR_TYPES as exc:
            return _render_error(exc)

    @mcp.tool(tags={"query", "write-gated"})
    async def trino_run_statement(
        statement: str = Field(
            description="One WRITE or DDL statement (INSERT/UPDATE/DELETE/MERGE/"
            "CTAS, CREATE/ALTER/DROP/TRUNCATE/GRANT/REVOKE/RENAME/COMMENT/CALL)."
        ),
        confirm: bool = Field(
            default=False,
            description="Must be true to submit; the server-side "
            "TRINO_CONNECTOR_ALLOW_WRITES switch must also be enabled. Never exposed "
            "as a way to bypass the switch.",
        ),
        catalog: str | None = Field(
            default=None, description="Optional default catalog for the statement."
        ),
        schema: str | None = Field(
            default=None, description="Optional default schema for the statement."
        ),
    ) -> dict:
        """Submit one gated WRITE/DDL statement to the write path.

        Requires BOTH confirm=true and the operator-enabled
        TRINO_CONNECTOR_ALLOW_WRITES server switch (default off). READ statements
        are rejected here and ADMIN statements are never submittable.
        CONCEPT:TRINO-001
        """
        try:
            statement_class = classify_statement(statement)
        except StatementGuardError as exc:
            return _render_error(exc)
        if statement_class is StatementClass.READ:
            return {
                "error": {
                    "code": "statement_not_writable",
                    "message": "READ statements must go through trino_run_query; "
                    "trino_run_statement submits WRITE/DDL only.",
                }
            }
        if statement_class not in (StatementClass.WRITE, StatementClass.DDL):
            return {
                "error": {
                    "code": "statement_class_not_submittable",
                    "class": statement_class.value,
                    "message": f"{statement_class.value.upper()} statements are not "
                    "submittable through this connector.",
                }
            }
        if confirm is not True:
            return {
                "error": {
                    "code": "confirm_required",
                    "message": "Set confirm=true to submit WRITE/DDL statements; "
                    "the server-side TRINO_CONNECTOR_ALLOW_WRITES switch must also be "
                    "enabled.",
                }
            }
        if not setting("TRINO_CONNECTOR_ALLOW_WRITES", False):
            return {
                "error": {
                    "code": "write_switch_disabled",
                    "message": "The server-side TRINO_CONNECTOR_ALLOW_WRITES switch is "
                    "off; writes are disabled regardless of the confirm argument.",
                }
            }
        try:
            client = get_client()
            return await run_blocking(
                client.run_write_statement,
                statement,
                catalog=catalog or None,
                schema=schema or None,
                timeout_s=_timeout_cap(),
            )
        except _CLIENT_ERROR_TYPES as exc:
            return _render_error(exc)

    # ------------------------------------------------------------------
    # Cluster and node information (CONCEPT:TRINO-004)
    # ------------------------------------------------------------------
    @mcp.tool(tags={"cluster"})
    async def trino_server_info() -> dict:
        """Report the coordinator's server identity from /v1/info. CONCEPT:TRINO-004"""
        try:
            client = get_client()
            return await run_blocking(client.get_server_info)
        except _CLIENT_ERROR_TYPES as exc:
            return _render_error(exc)

    @mcp.tool(tags={"cluster"})
    async def trino_list_nodes() -> dict:
        """List the cluster's nodes from system.runtime.nodes. CONCEPT:TRINO-004"""
        try:
            client = get_client()
            return await run_blocking(client.list_nodes)
        except _CLIENT_ERROR_TYPES as exc:
            return _render_error(exc)

    @mcp.tool(tags={"cluster"})
    async def trino_cluster_summary() -> dict:
        """Summarize the cluster: server identity, nodes, query-state census.

        Trino 476 exposes no anonymous /v1/node or /v1/cluster endpoint, so
        this composes /v1/info, system.runtime.nodes, and a query-state count
        instead. CONCEPT:TRINO-004
        """
        try:
            client = get_client()
            return await run_blocking(client.cluster_summary)
        except _CLIENT_ERROR_TYPES as exc:
            return _render_error(exc)
