"""Bounded Trino query-engine client over the ``/v1/statement`` protocol.

Trino 476 facts pinned by live read-only probes against the deployed cluster
(2026-12-08): ``POST /v1/statement`` carries the statement as the RAW request
body (a JSON wrapper is parsed as SQL and fails); responses page through
``nextUri`` with ``stats.state``, ``columns``, ``data``, in-band ``error``
objects (whose ``failureInfo`` carries Java stack traces that are never
forwarded), and ``updateType``/``updateCount``; ``X-Trino-User`` is required
for statement endpoints; ``/v1/info`` serves server identity; ``/v1/node``
answers 401 and ``/v1/cluster`` does not exist, so cluster info comes from
``system.runtime.nodes`` plus ``/v1/info``. Cancellation is
``CALL system.runtime.kill_query(...)``.

Every pagination hop re-checks the configured origin, statement sizes and row
counts stay bounded, and identifiers/query ids are validated before they are
interpolated into SQL — validated Trino identifiers cannot contain quotes,
so interpolation is injection-free by construction.
"""

from __future__ import annotations

import re
import time
from collections import Counter
from typing import Any
from urllib.parse import urlsplit

import httpx
from scion_sdk.exceptions import RefusalError

from ..statement_guard import StatementClass, classify_statement
from .api_client_base import ApiClientBase, _origin

_STATEMENT_PATH = "/v1/statement"
_INFO_PATH = "/v1/info"

#: Terminal query states; a page without ``nextUri`` is terminal regardless.
TERMINAL_STATES = frozenset({"FINISHED", "FAILED", "CANCELED"})

_IDENTIFIER_RE = re.compile(r"^[a-z_][a-z0-9_]*$")
_QUERY_ID_RE = re.compile(r"^[0-9]{8}_[0-9]{6}_[0-9]+_[a-z0-9]+$")

_DEFAULT_MAX_ROWS = 1000
_DEFAULT_TIMEOUT_S = 60.0
_BROWSE_MAX_ROWS = 10_000
_BROWSE_TIMEOUT_S = 120.0
_MAX_ERROR_MESSAGE_CHARS = 2048
_MAX_VALUE_CHARS = 2048
_MAX_REASON_CHARS = 256

_ERROR_KEYS = ("message", "errorCode", "errorName", "errorType", "errorLocation")


class TrinoApiError(RuntimeError):
    """A bounded, sanitized Trino failure (statement, origin, or protocol)."""

    def __init__(self, kind: str, details: dict[str, Any], *, status: int = 0) -> None:
        self.kind = kind
        self.details = details
        self.status = status
        super().__init__(str(details.get("message") or kind))


def validate_identifier(value: Any, kind: str) -> str:
    """Return the normalized unquoted Trino identifier or reject the input.

    Only plain Trino identifiers are accepted (letters/digits/underscore, not
    starting with a digit, case-folded to lowercase). Quoted identifiers with
    spaces or special characters are rejected fail-closed: browse arguments
    name real catalogs, schemas, and tables, and nothing else may reach SQL.
    """
    if not isinstance(value, str) or len(value) > 128:
        raise RefusalError("invalid_request", f"Invalid {kind} identifier")
    normalized = value.strip().lower()
    if not _IDENTIFIER_RE.fullmatch(normalized):
        raise RefusalError(
            "invalid_request",
            f"Invalid {kind} identifier {value!r}: expected a plain Trino "
            "identifier (lowercase letters, digits, underscore; not starting "
            "with a digit); quoted identifiers are not accepted",
        )
    return normalized


def validate_query_id(value: Any) -> str:
    """Return the query id or reject it; the charset makes SQL-literal use safe."""
    if not isinstance(value, str) or not _QUERY_ID_RE.fullmatch(value.strip()):
        raise RefusalError("invalid_request", f"Invalid Trino query id {value!r}")
    return value.strip()


def _sanitize_error(raw: Any) -> dict[str, Any]:
    """Keep the bounded Trino error fields; never forward failureInfo/stacks."""
    if not isinstance(raw, dict):
        return {"message": "Trino reported an unstructured error"}
    details: dict[str, Any] = {}
    for key in _ERROR_KEYS:
        if key not in raw:
            continue
        value = raw[key]
        if key == "message":
            text = str(value or "")[:_MAX_ERROR_MESSAGE_CHARS]
            details[key] = text
        elif key == "errorLocation" and isinstance(value, dict):
            details[key] = {
                "lineNumber": value.get("lineNumber"),
                "columnNumber": value.get("columnNumber"),
            }
        else:
            details[key] = value
    if "message" not in details:
        details["message"] = "Trino reported an error without a message"
    return details


def _bound_value(value: Any) -> Any:
    if isinstance(value, str) and len(value) > _MAX_VALUE_CHARS:
        return value[:_MAX_VALUE_CHARS]
    return value


def _bound_rows(rows: list[list[Any]]) -> list[list[Any]]:
    return [[_bound_value(value) for value in row] for row in rows]


class ApiClientTrino(ApiClientBase):
    """Typed Trino operations: browse, query lifecycle, and cluster info."""

    def __init__(
        self,
        base_url: str,
        auth: Any,
        tls_profile: Any = None,
        *,
        allow_plaintext: bool = False,
        trino_user: str = "",
        transport: Any = None,
    ) -> None:
        super().__init__(
            base_url,
            auth,
            tls_profile,
            allow_plaintext=allow_plaintext,
            transport=transport,
        )
        user = str(trino_user or "").strip()
        if user and (len(user) > 256 or any(c in user for c in "\x00\r\n")):
            raise ValueError(
                "TRINO_CONNECTOR_USER must be a plain Trino identity (max 256 "
                "characters, no control characters)"
            )
        # The Trino access identity travels as a protocol header, never as a
        # tool argument; X-Trino-Source attributes queries to this connector.
        # The default mode leaves the identity optional: unset sends no
        # X-Trino-User header, and every other mode requires one upstream.
        self.trino_user = user
        if user:
            self.session.headers["X-Trino-User"] = user
        self.session.headers["X-Trino-Source"] = "trino-connector"

    # ------------------------------------------------------------------
    # Statement protocol primitives
    # ------------------------------------------------------------------
    def _submit(
        self, statement: str, *, catalog: str | None, schema: str | None
    ) -> dict[str, Any]:
        headers = {"Content-Type": "application/json"}
        if catalog:
            headers["X-Trino-Catalog"] = validate_identifier(catalog, "catalog")
        if schema:
            headers["X-Trino-Schema"] = validate_identifier(schema, "schema")
        page = self.request(
            "POST",
            _STATEMENT_PATH,
            content=statement.encode("utf-8"),
            headers=headers,
        )
        if not isinstance(page, dict) or not page.get("id"):
            raise TrinoApiError(
                "protocol", {"message": "statement endpoint returned no query id"}
            )
        return page

    def _same_origin_path(self, next_uri: Any) -> str:
        """Resolve a pagination URL, refusing anything off the configured origin."""
        try:
            parsed = urlsplit(str(next_uri or ""))
        except ValueError as exc:
            raise TrinoApiError(
                "origin", {"message": "statement pagination URL is malformed"}
            ) from exc
        base = urlsplit(self.base_url)
        try:
            same_origin = _origin(parsed) == _origin(base)
        except ValueError as exc:
            raise TrinoApiError(
                "origin", {"message": "statement pagination URL is malformed"}
            ) from exc
        if not same_origin or not parsed.path.startswith("/"):
            raise TrinoApiError(
                "origin",
                {
                    "message": "statement pagination left the configured service "
                    "origin; the response was not fetched"
                },
            )
        return parsed.path + (f"?{parsed.query}" if parsed.query else "")

    def _run_statement(
        self,
        statement: str,
        *,
        catalog: str | None = None,
        schema: str | None = None,
        max_rows: int | None = None,
        deadline: float | None = None,
        collect: bool = True,
    ) -> dict[str, Any]:
        """Submit one statement and page it to a terminal state or a bound."""
        page = self._submit(statement, catalog=catalog, schema=schema)
        query_id = str(page["id"])
        columns: list[str] = []
        rows: list[list[Any]] = []
        truncated = False
        timed_out = False
        state = ""
        while True:
            error = page.get("error")
            if error:
                raise TrinoApiError("statement", _sanitize_error(error))
            state = str((page.get("stats") or {}).get("state") or state)
            if page.get("columns"):
                columns = [str(column.get("name") or "") for column in page["columns"]]
            if collect:
                data = page.get("data") or []
                if max_rows is not None and len(rows) + len(data) > max_rows:
                    room = max(0, max_rows - len(rows))
                    rows.extend(data[:room])
                    truncated = True
                    break
                rows.extend(data)
            next_uri = page.get("nextUri")
            if not next_uri:
                break
            if deadline is not None and time.monotonic() > deadline:
                timed_out = True
                break
            page = self.request("GET", self._same_origin_path(next_uri))
        cancel_requested = False
        if truncated or timed_out:
            cancel_requested = self._best_effort_cancel(query_id)
        return {
            "query_id": query_id,
            "state": state or ("FINISHED" if not page.get("nextUri") else "RUNNING"),
            "columns": columns,
            "rows": _bound_rows(rows),
            "row_count": len(rows),
            "truncated": truncated,
            "timed_out": timed_out,
            "cancel_requested": cancel_requested,
            "update_type": page.get("updateType"),
            "update_count": page.get("updateCount"),
        }

    def _best_effort_cancel(self, query_id: str) -> bool:
        """Cancel a query this client stopped paging; report whether it landed."""
        try:
            self._kill(query_id, reason="trino-connector bounded read envelope")
        except (TrinoApiError, RefusalError, ValueError, httpx.HTTPStatusError):
            return False
        return True

    def _kill(self, query_id: str, *, reason: str) -> dict[str, Any]:
        message = re.sub(r"[^\x20-\x7e]", " ", reason)[:_MAX_REASON_CHARS]
        statement = (
            "CALL system.runtime.kill_query("
            f"query_id => '{validate_query_id(query_id)}', "
            f"message => '{message.replace(chr(39), chr(39) * 2)}')"
        )
        return self._run_statement(
            statement,
            collect=False,
            deadline=time.monotonic() + _BROWSE_TIMEOUT_S,
        )

    # ------------------------------------------------------------------
    # Query lifecycle
    # ------------------------------------------------------------------
    def run_query(
        self,
        statement: str,
        *,
        catalog: str | None = None,
        schema: str | None = None,
        max_rows: int = _DEFAULT_MAX_ROWS,
        timeout_s: float = _DEFAULT_TIMEOUT_S,
    ) -> dict[str, Any]:
        """Run one READ statement with a bounded rows/deadline envelope."""
        if classify_statement(statement) is not StatementClass.READ:
            raise RefusalError(
                "statement_not_read",
                "run_query accepts READ statements only; route writes and DDL "
                "through the confirm-gated write path",
            )
        if float(timeout_s) <= 0:
            raise ValueError("timeout_s must be positive")
        return self._run_statement(
            statement,
            catalog=catalog,
            schema=schema,
            max_rows=max(1, int(max_rows)),
            deadline=time.monotonic() + float(timeout_s),
        )

    def run_write_statement(
        self,
        statement: str,
        *,
        catalog: str | None = None,
        schema: str | None = None,
        timeout_s: float = _DEFAULT_TIMEOUT_S,
    ) -> dict[str, Any]:
        """Submit one already-gated WRITE/DDL statement and page it to terminal.

        The class gate, ``confirm`` argument, and server-side write switch are
        enforced by the tool layer before this primitive is reached.
        """
        if float(timeout_s) <= 0:
            raise ValueError("timeout_s must be positive")
        return self._run_statement(
            statement,
            catalog=catalog,
            schema=schema,
            collect=False,
            deadline=time.monotonic() + float(timeout_s),
        )

    def query_status(self, query_id: str) -> dict[str, Any]:
        """Return one query's runtime state from ``system.runtime.queries``."""
        qid = validate_query_id(query_id)
        statement = (
            'SELECT "query_id", "state", "user", "source", "resource_group_id", '
            '"queued_time_ms", "analysis_time_ms", "planning_time_ms", "created", '
            '"started", "last_heartbeat", "end", "error_type", "error_code" '
            f"FROM system.runtime.queries WHERE \"query_id\" = '{qid}'"
        )
        envelope = self._run_statement(
            statement, deadline=time.monotonic() + _BROWSE_TIMEOUT_S
        )
        if not envelope["rows"]:
            return {"query_id": qid, "found": False}
        record = dict(zip(envelope["columns"], envelope["rows"][0], strict=True))
        return {"query_id": qid, "found": True, **record}

    def cancel_query(self, query_id: str) -> dict[str, Any]:
        """Cancel one running query via ``system.runtime.kill_query``."""
        qid = validate_query_id(query_id)
        envelope = self._kill(qid, reason="cancelled via trino-connector")
        return {
            "query_id": qid,
            "cancelled": True,
            "state": envelope["state"],
            "update_type": envelope["update_type"],
        }

    # ------------------------------------------------------------------
    # Catalog browse
    # ------------------------------------------------------------------
    def list_catalogs(self) -> dict[str, Any]:
        statement = (
            'SELECT "catalog_name", "connector_id", "connector_name" '
            'FROM system.metadata.catalogs ORDER BY "catalog_name"'
        )
        envelope = self._run_statement(
            statement, deadline=time.monotonic() + _BROWSE_TIMEOUT_S
        )
        catalogs = [
            {
                "name": row[0],
                "connector_id": _bound_value(row[1]) if len(row) > 1 else None,
                "connector_name": _bound_value(row[2]) if len(row) > 2 else None,
            }
            for row in envelope["rows"]
        ]
        return {"catalogs": catalogs}

    def list_schemas(self, catalog: str) -> dict[str, Any]:
        name = validate_identifier(catalog, "catalog")
        envelope = self._run_statement(
            f"SHOW SCHEMAS FROM {name}", deadline=time.monotonic() + _BROWSE_TIMEOUT_S
        )
        schemas = [str(row[0]) for row in envelope["rows"] if row]
        return {"catalog": name, "schemas": schemas}

    def list_tables(self, catalog: str, schema: str) -> dict[str, Any]:
        catalog_name = validate_identifier(catalog, "catalog")
        schema_name = validate_identifier(schema, "schema")
        statement = (
            'SELECT "table_name", "table_type" '
            f"FROM {catalog_name}.{schema_name}.information_schema.tables "
            'ORDER BY "table_name"'
        )
        envelope = self._run_statement(
            statement, deadline=time.monotonic() + _BROWSE_TIMEOUT_S
        )
        tables = [
            {
                "name": str(row[0]),
                "table_type": _bound_value(row[1]) if len(row) > 1 else None,
            }
            for row in envelope["rows"]
        ]
        return {
            "catalog": catalog_name,
            "schema": schema_name,
            "tables": tables,
        }

    def describe_table(self, catalog: str, schema: str, table: str) -> dict[str, Any]:
        catalog_name = validate_identifier(catalog, "catalog")
        schema_name = validate_identifier(schema, "schema")
        table_name = validate_identifier(table, "table")
        statement = (
            'SELECT "column_name", "ordinal_position", "data_type", "is_nullable", '
            '"column_default" '
            f"FROM {catalog_name}.{schema_name}.information_schema.columns "
            f'WHERE "table_name" = \'{table_name}\' ORDER BY "ordinal_position"'
        )
        envelope = self._run_statement(
            statement, deadline=time.monotonic() + _BROWSE_TIMEOUT_S
        )
        columns = [
            {
                "name": str(row[0]),
                "position": row[1],
                "type": _bound_value(row[2]) if len(row) > 2 else None,
                "nullable": _bound_value(row[3]) if len(row) > 3 else None,
                "default": _bound_value(row[4]) if len(row) > 4 else None,
            }
            for row in envelope["rows"]
        ]
        return {
            "catalog": catalog_name,
            "schema": schema_name,
            "table": table_name,
            "columns": columns,
        }

    def show_stats(self, catalog: str, schema: str, table: str) -> dict[str, Any]:
        catalog_name = validate_identifier(catalog, "catalog")
        schema_name = validate_identifier(schema, "schema")
        table_name = validate_identifier(table, "table")
        envelope = self._run_statement(
            f"SHOW STATS FOR {catalog_name}.{schema_name}.{table_name}",
            deadline=time.monotonic() + _BROWSE_TIMEOUT_S,
        )
        return {
            "catalog": catalog_name,
            "schema": schema_name,
            "table": table_name,
            "columns": envelope["columns"],
            "rows": envelope["rows"],
        }

    # ------------------------------------------------------------------
    # Cluster and node information
    # ------------------------------------------------------------------
    def get_server_info(self) -> dict[str, Any]:
        info = self.request("GET", _INFO_PATH)
        if not isinstance(info, dict) or "nodeVersion" not in info:
            raise TrinoApiError(
                "protocol", {"message": "/v1/info returned no server identity"}
            )
        node_version = info.get("nodeVersion") or {}
        return {
            "version": _bound_value(node_version.get("version")),
            "environment": _bound_value(info.get("environment")),
            "coordinator": info.get("coordinator"),
            "starting": info.get("starting"),
            "uptime": _bound_value(info.get("uptime")),
        }

    def list_nodes(self) -> dict[str, Any]:
        statement = (
            'SELECT "node_id", "http_uri", "node_version", "coordinator", "state" '
            'FROM system.runtime.nodes ORDER BY "node_id"'
        )
        envelope = self._run_statement(
            statement, deadline=time.monotonic() + _BROWSE_TIMEOUT_S
        )
        nodes = [
            {
                "node_id": _bound_value(row[0]) if len(row) > 0 else None,
                "http_uri": _bound_value(row[1]) if len(row) > 1 else None,
                "node_version": _bound_value(row[2]) if len(row) > 2 else None,
                "coordinator": row[3] if len(row) > 3 else None,
                "state": _bound_value(row[4]) if len(row) > 4 else None,
            }
            for row in envelope["rows"]
        ]
        return {"nodes": nodes}

    def cluster_summary(self) -> dict[str, Any]:
        """Server identity, node census, and query-state counts in one call."""
        server = self.get_server_info()
        nodes = self.list_nodes()["nodes"]
        envelope = self._run_statement(
            'SELECT "query_id", "state" FROM system.runtime.queries',
            max_rows=_BROWSE_MAX_ROWS,
            deadline=time.monotonic() + _BROWSE_TIMEOUT_S,
        )
        counts = Counter(str(row[1]) for row in envelope["rows"] if len(row) > 1)
        active = sum(
            count for state, count in counts.items() if state not in TERMINAL_STATES
        )
        return {
            "server": server,
            "node_count": len(nodes),
            "nodes": nodes,
            "query_state_counts": dict(sorted(counts.items())),
            "active_queries": active,
        }
