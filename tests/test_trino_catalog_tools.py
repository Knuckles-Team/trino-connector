"""Catalog browse over the mocked statement transport (CONN-TRINO-CONNECTOR-R006).

Every browse operation's dispatch, result mapping, identity headers, and
identifier rejection — all through the real client on httpx.MockTransport.
"""

import httpx
import pytest
from scion_sdk.exceptions import RefusalError

from tests.conftest import statement_page
from trino_connector.api import ApiClientTrino, TrinoApiError

pytestmark = pytest.mark.spec("CONN-TRINO-CONNECTOR-R006")


BAD_IDENTIFIERS = [
    "",
    "   ",
    "Lake;house",
    "a b",
    "1abc",
    "_bad-start",
    'quoted"id',
    "a'*OR*1='1",
    "tab\tname",
    "x" * 129,
]


def _record_handler(script, seen):
    def respond(request):
        seen.append(request)
        for matcher, page in script:
            if matcher(request):
                return httpx.Response(200, json=page)
        raise AssertionError(f"unexpected request: {request.method} {request.url}")

    return respond


def test_list_catalogs_maps_rows_and_sends_identity(trino_client_factory):
    seen = []

    def respond(request):
        seen.append(request)
        assert request.method == "POST"
        assert request.url.path == "/v1/statement"
        assert request.headers["X-Trino-User"] == "lane-test"
        assert request.headers["X-Trino-Source"] == "trino-connector"
        body = request.content.decode()
        assert "system.metadata.catalogs" in body
        return httpx.Response(
            200,
            json=statement_page(
                state="FINISHED",
                columns=["catalog_name", "connector_id", "connector_name"],
                data=[
                    ["jmx", "jmx", "JMX"],
                    ["lakehouse", "iceberg", "Lakehouse"],
                    ["memory", "memory", "Memory"],
                ],
            ),
        )

    client = trino_client_factory(respond)
    result = client.list_catalogs()
    assert result == {
        "catalogs": [
            {"name": "jmx", "connector_id": "jmx", "connector_name": "JMX"},
            {
                "name": "lakehouse",
                "connector_id": "iceberg",
                "connector_name": "Lakehouse",
            },
            {"name": "memory", "connector_id": "memory", "connector_name": "Memory"},
        ]
    }
    assert len(seen) == 1


def test_list_schemas_normalizes_and_validates(trino_client_factory):
    seen = []

    def respond(request):
        seen.append(request)
        body = request.content.decode()
        assert body.startswith("SHOW SCHEMAS FROM lakehouse")
        return httpx.Response(
            200,
            json=statement_page(
                state="FINISHED", columns=["Schema"], data=[["analytics"], ["default"]]
            ),
        )

    client = trino_client_factory(respond)
    result = client.list_schemas("LAKEHOUSE")
    assert result == {"catalog": "lakehouse", "schemas": ["analytics", "default"]}
    assert len(seen) == 1


def test_list_tables_reads_information_schema(trino_client_factory):
    seen = []

    def respond(request):
        seen.append(request)
        body = request.content.decode()
        assert "lakehouse.analytics.information_schema.tables" in body
        return httpx.Response(
            200,
            json=statement_page(
                state="FINISHED",
                columns=["table_name", "table_type"],
                data=[["orders", "BASE TABLE"], ["orders_v", "VIEW"]],
            ),
        )

    client = trino_client_factory(respond)
    result = client.list_tables("lakehouse", "analytics")
    assert result == {
        "catalog": "lakehouse",
        "schema": "analytics",
        "tables": [
            {"name": "orders", "table_type": "BASE TABLE"},
            {"name": "orders_v", "table_type": "VIEW"},
        ],
    }
    assert len(seen) == 1


def test_describe_table_maps_columns(trino_client_factory):
    seen = []

    def respond(request):
        seen.append(request)
        body = request.content.decode()
        assert "lakehouse.analytics.information_schema.columns" in body
        assert "WHERE \"table_name\" = 'orders'" in body
        return httpx.Response(
            200,
            json=statement_page(
                state="FINISHED",
                columns=[
                    "column_name",
                    "ordinal_position",
                    "data_type",
                    "is_nullable",
                    "column_default",
                ],
                data=[
                    ["id", 1, "bigint", "false", None],
                    ["amount", 2, "double", "true", None],
                ],
            ),
        )

    client = trino_client_factory(respond)
    result = client.describe_table("lakehouse", "analytics", "orders")
    assert result["table"] == "orders"
    assert result["columns"] == [
        {
            "name": "id",
            "position": 1,
            "type": "bigint",
            "nullable": "false",
            "default": None,
        },
        {
            "name": "amount",
            "position": 2,
            "type": "double",
            "nullable": "true",
            "default": None,
        },
    ]
    assert len(seen) == 1


def test_show_stats_returns_generic_envelope(trino_client_factory):
    seen = []

    def respond(request):
        seen.append(request)
        body = request.content.decode()
        assert body.startswith("SHOW STATS FOR lakehouse.analytics.orders")
        return httpx.Response(
            200,
            json=statement_page(
                state="FINISHED",
                columns=["column_name", "distinct_values_counts"],
                data=[["id", [0.0, 0.0]]],
            ),
        )

    client = trino_client_factory(respond)
    result = client.show_stats("lakehouse", "analytics", "orders")
    assert result["columns"] == ["column_name", "distinct_values_counts"]
    assert result["rows"] == [["id", [0.0, 0.0]]]
    assert len(seen) == 1


@pytest.mark.parametrize(
    "method,args",
    [
        ("list_schemas", ("bad;name",)),
        ("list_tables", ("lakehouse", "bad name")),
        ("list_tables", ("1bad", "ok")),
        ("describe_table", ("lakehouse", "ok", "t' OR 1=1")),
        ("show_stats", ("lakehouse", 'sch"ema', "t")),
    ],
)
def test_identifiers_rejected_before_any_request(trino_client_factory, method, args):
    seen = []
    client = trino_client_factory(_record_handler([], seen))
    with pytest.raises(RefusalError, match="[Ii]nvalid"):
        getattr(client, method)(*args)
    assert seen == []


def test_bad_identifiers_parametrized_surface(trino_client_factory):
    seen = []
    client = trino_client_factory(_record_handler([], seen))
    for bad in BAD_IDENTIFIERS:
        with pytest.raises(RefusalError):
            client.list_schemas(bad)
    assert seen == []


def test_non_string_identifier_rejected(trino_client_factory):
    seen = []
    client = trino_client_factory(_record_handler([], seen))
    with pytest.raises(RefusalError):
        client.list_tables(None, "analytics")  # type: ignore[arg-type]
    assert seen == []


def test_browse_pages_cursors_on_same_origin(trino_client_factory):
    seen = []

    def respond(request):
        seen.append(request)
        if request.method == "POST":
            return httpx.Response(
                200,
                json=statement_page(
                    query_id="20261208_000000_00002_abcd2",
                    state="RUNNING",
                    next_uri="https://trino.test.invalid/v1/statement/queued/2/1",
                    columns=["catalog_name", "connector_id", "connector_name"],
                    data=[["memory", "memory", "Memory"]],
                ),
            )
        assert request.url.path == "/v1/statement/queued/2/1"
        assert request.headers["X-Trino-User"] == "lane-test"
        return httpx.Response(
            200,
            json=statement_page(
                query_id="20261208_000000_00002_abcd2",
                state="FINISHED",
                data=[["system", "system", "System"]],
            ),
        )

    client = trino_client_factory(respond)
    result = client.list_catalogs()
    assert [row["name"] for row in result["catalogs"]] == ["memory", "system"]
    assert len(seen) == 2


def test_inband_error_is_sanitized_and_stack_free(trino_client_factory):
    def respond(request):
        return httpx.Response(
            200,
            json=statement_page(
                state="FAILED",
                error={
                    "message": "line 1:1: mismatched input",
                    "errorCode": 1,
                    "errorName": "SYNTAX_ERROR",
                    "errorType": "USER_ERROR",
                    "errorLocation": {"lineNumber": 1, "columnNumber": 1},
                    "failureInfo": {
                        "type": "io.trino.sql.parser.ParsingException",
                        "message": "stack below",
                        "stack": ["io.trino.secret.Frame(Trino.java:1)"],
                    },
                },
            ),
        )

    client = trino_client_factory(respond)
    with pytest.raises(TrinoApiError) as excinfo:
        client.list_schemas("lakehouse")
    details = excinfo.value.details
    assert excinfo.value.kind == "statement"
    assert details["errorName"] == "SYNTAX_ERROR"
    assert details["errorLocation"] == {"lineNumber": 1, "columnNumber": 1}
    assert "failureInfo" not in details
    assert "stack" not in str(details)


def test_http_error_status_propagates(trino_client_factory):
    def respond(request):
        return httpx.Response(401, json={"message": "authentication required"})

    client = trino_client_factory(respond)
    with pytest.raises(httpx.HTTPStatusError):
        client.list_catalogs()


def test_trino_user_optional_and_header_safe():
    with pytest.raises(ValueError):
        ApiClientTrino(
            "https://trino.test.invalid",
            httpx.Auth(),
            trino_user="bad\r\nX-Injected: 1",
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json={})),
        )
    client = ApiClientTrino(
        "https://trino.test.invalid",
        httpx.Auth(),
        trino_user="  ",
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={})),
    )
    assert client.trino_user == ""
    assert "X-Trino-User" not in client.session.headers
