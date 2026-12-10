"""Tool-use contracts, surface links, data locations and business roles of trino-connector.

The SDK serves this declaration as the connector's surface ontology and checks it
against the served tools, prompts and skills (SCION-CONNECTOR-CONTROL-R916).
"""

from scion_sdk.surface_contracts import (
    BusinessRole,
    DataLocation,
    Refusal,
    SurfaceLink,
    ToolStep,
    ToolUseContract,
)

CONTRACTS: tuple[ToolUseContract, ...] = (
    ToolUseContract(
        task="browse-trino-catalog",
        description="Discover the catalogs, schemas, tables and columns a Trino cluster serves.",
        steps=(
            ToolStep(
                tool="trino_list_catalogs",
                params=(),
                result=("catalogs",),
            ),
            ToolStep(
                tool="trino_list_schemas",
                params=("catalog",),
                result=("schemas",),
                refusals=(
                    Refusal(
                        code="invalid_request",
                        when="the catalog identifier fails validation",
                    ),
                ),
            ),
            ToolStep(
                tool="trino_list_tables",
                params=("catalog", "schema"),
                result=("tables",),
                refusals=(
                    Refusal(
                        code="invalid_request",
                        when="the catalog or schema identifier fails validation",
                    ),
                ),
            ),
            ToolStep(
                tool="trino_describe_table",
                params=("catalog", "schema", "table"),
                result=("columns",),
                refusals=(
                    Refusal(
                        code="invalid_request",
                        when="an identifier fails validation",
                    ),
                ),
            ),
            ToolStep(
                tool="trino_show_stats",
                params=("catalog", "schema", "table"),
                result=("columns", "rows"),
                refusals=(
                    Refusal(
                        code="invalid_request",
                        when="an identifier fails validation",
                    ),
                ),
            ),
        ),
    ),
    ToolUseContract(
        task="run-a-read-query",
        description="Run one READ statement inside the bounded rows/timeout envelope.",
        steps=(
            ToolStep(
                tool="trino_run_query",
                params=("statement", "catalog", "schema"),
                result=(
                    "query_id",
                    "state",
                    "columns",
                    "rows",
                    "truncated",
                    "timed_out",
                ),
                refusals=(
                    Refusal(
                        code="statement_not_read",
                        when="the statement is not a READ statement",
                    ),
                    Refusal(
                        code="statement_rejected",
                        when="the statement classifier rejects the payload",
                    ),
                ),
            ),
        ),
    ),
    ToolUseContract(
        task="submit-a-write-statement",
        description="Submit one WRITE or DDL statement through the confirm-gated write path.",
        steps=(
            ToolStep(
                tool="trino_run_statement",
                params=("statement", "confirm", "catalog", "schema"),
                result=("query_id", "state", "truncated", "timed_out"),
                refusals=(
                    Refusal(
                        code="statement_not_writable",
                        when="the statement is a READ statement",
                    ),
                    Refusal(
                        code="statement_class_not_submittable",
                        when="the statement is ADMIN or unclassifiable",
                    ),
                    Refusal(
                        code="confirm_required",
                        when="confirm is not true",
                    ),
                    Refusal(
                        code="write_switch_disabled",
                        when="TRINO_CONNECTOR_ALLOW_WRITES is off",
                    ),
                ),
            ),
        ),
    ),
    ToolUseContract(
        task="track-a-query",
        description="Follow a running query's state and cancel it when needed.",
        steps=(
            ToolStep(
                tool="trino_query_status",
                params=("query_id",),
                result=("query_id", "found", "state"),
                refusals=(
                    Refusal(
                        code="invalid_request",
                        when="the query id fails validation",
                    ),
                ),
            ),
            ToolStep(
                tool="trino_cancel_query",
                params=("query_id", "confirm"),
                result=("query_id", "cancelled", "state"),
                refusals=(
                    Refusal(
                        code="confirm_required",
                        when="confirm is not true",
                    ),
                ),
            ),
        ),
    ),
    ToolUseContract(
        task="inspect-the-cluster",
        description="Read the coordinator identity, the node census and the query-state counts.",
        steps=(
            ToolStep(
                tool="trino_server_info",
                params=(),
                result=("version", "coordinator", "uptime"),
            ),
            ToolStep(
                tool="trino_list_nodes",
                params=(),
                result=("nodes",),
            ),
            ToolStep(
                tool="trino_cluster_summary",
                params=(),
                result=("server", "node_count", "query_state_counts", "active_queries"),
            ),
        ),
    ),
)

LINKS: tuple[SurfaceLink, ...] = (
    SurfaceLink(
        task="browse-trino-catalog",
        tools=(
            "trino_list_catalogs",
            "trino_list_schemas",
            "trino_list_tables",
            "trino_describe_table",
            "trino_show_stats",
        ),
        prompts=("trino-connector-operator", "trino-connector-data-analyst"),
        skills=("trino-starter",),
    ),
    SurfaceLink(
        task="run-a-read-query",
        tools=("trino_run_query",),
        prompts=("trino-connector-operator", "trino-connector-data-analyst"),
        skills=("trino-starter",),
    ),
    SurfaceLink(
        task="submit-a-write-statement",
        tools=("trino_run_statement",),
        prompts=("trino-connector-operator",),
        skills=("trino-starter",),
    ),
    SurfaceLink(
        task="track-a-query",
        tools=("trino_query_status", "trino_cancel_query"),
        prompts=("trino-connector-operator", "trino-connector-data-analyst"),
        skills=("trino-starter",),
    ),
    SurfaceLink(
        task="inspect-the-cluster",
        tools=("trino_server_info", "trino_list_nodes", "trino_cluster_summary"),
        prompts=("trino-connector-operator",),
        skills=("trino-starter",),
    ),
)

LOCATIONS: tuple[DataLocation, ...] = (
    DataLocation(
        "trino-catalogs",
        ("TrinoCatalog",),
        "TRINO_CONNECTOR_BASE_URL",
        "trino_list_catalogs",
        federation_key="name",
    ),
    DataLocation(
        "trino-tables",
        ("TrinoTable", "TrinoColumn"),
        "TRINO_CONNECTOR_BASE_URL",
        "trino_list_tables",
        federation_key="name",
    ),
)

ROLES: tuple[BusinessRole, ...] = (
    BusinessRole(
        "data analyst",
        tasks=(
            "browse-trino-catalog",
            "run-a-read-query",
            "track-a-query",
        ),
        description="Answers questions from Trino tables with bounded reads.",
    ),
)
