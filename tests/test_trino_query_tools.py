"""Query lifecycle over the mocked statement transport (CONN-TRINO-CONNECTOR-R007).

Submit, multi-page cursor polling, row-cap truncation, deadline expiry,
in-band and HTTP error paths, status lookup (found / not found), cancel
validation, and same-origin enforcement on pagination URLs.
"""

import httpx
import pytest
from scion_sdk.exceptions import RefusalError

from tests.conftest import statement_page
from trino_connector.api import TrinoApiError

pytestmark = pytest.mark.spec("CONN-TRINO-CONNECTOR-R007")


QID = "20261208_040145_00001_yf9b8"

GOOD_QUERY_IDS = [
    QID,
    "20261208_040145_00000_deadbee",
    "20260101_000000_1_abcdef012345",
]

BAD_QUERY_IDS = [
    "",
    "not-a-query-id",
    "20261208_040145_00001_yf9b8'; DROP TABLE x; --",
    "20261208_040145_00001_YF9B8",
    "../v1/statement",
]

# Surrounding whitespace is stripped before validation; these stay valid.
STRIPPED_VALID_QUERY_IDS = [QID + " ", QID + "\n"]


def _multi_page_handler(pages, seen):
    """Serve a scripted sequence of statement pages keyed by request order."""
    state = {"index": 0}

    def respond(request):
        seen.append(request)
        if request.method == "POST":
            assert request.url.path == "/v1/statement"
            page = pages[min(state["index"], len(pages) - 1)]
            state["index"] += 1
            return httpx.Response(200, json=page)
        # Pagination GET: only same-origin paths arrive here.
        assert request.url.path.startswith("/v1/statement/")
        page = pages[min(state["index"], len(pages) - 1)]
        state["index"] += 1
        return httpx.Response(200, json=page)

    return respond


def test_run_query_polls_cursor_to_terminal(trino_client_factory):
    seen = []
    pages = [
        statement_page(
            query_id=QID,
            state="QUEUED",
            next_uri="https://trino.test.invalid/v1/statement/queued/x/1",
        ),
        statement_page(
            query_id=QID,
            state="RUNNING",
            next_uri="https://trino.test.invalid/v1/statement/2/2",
            columns=["one"],
            data=[[1]],
        ),
        statement_page(
            query_id=QID,
            state="FINISHED",
            columns=["one"],
            data=[[2], [3]],
        ),
    ]
    client = trino_client_factory(_multi_page_handler(pages, seen))
    result = client.run_query("SELECT 1 UNION ALL SELECT 2", max_rows=10)
    assert result["query_id"] == QID
    assert result["state"] == "FINISHED"
    assert result["columns"] == ["one"]
    assert result["rows"] == [[1], [2], [3]]
    assert result["row_count"] == 3
    assert result["truncated"] is False
    assert result["timed_out"] is False
    assert len(seen) == 3


def test_run_query_row_cap_truncates_and_cancels(trino_client_factory):
    seen = []

    def respond(request):
        seen.append(request)
        body = request.content.decode() if request.method == "POST" else ""
        if "kill_query" in body:
            return httpx.Response(
                200,
                json=statement_page(query_id=QID, state="FINISHED", update_type="CALL"),
            )
        return httpx.Response(
            200,
            json=statement_page(
                query_id=QID,
                state="RUNNING",
                next_uri="https://trino.test.invalid/v1/statement/2/2",
                columns=["n"],
                data=[[1], [2], [3], [4], [5]],
            ),
        )

    client = trino_client_factory(respond)
    result = client.run_query("SELECT x FROM system.remote_tables", max_rows=3)
    assert result["rows"] == [[1], [2], [3]]
    assert result["row_count"] == 3
    assert result["truncated"] is True
    assert result["cancel_requested"] is True
    # The over-cap page stopped the polling; the cancel CALL followed.
    assert len(seen) == 2
    assert "kill_query" in seen[1].content.decode()


def test_run_query_deadline_stops_polling(trino_client_factory):
    seen = []

    def respond(request):
        seen.append(request)
        if len(seen) == 1:
            return httpx.Response(
                200,
                json=statement_page(
                    query_id=QID,
                    state="RUNNING",
                    next_uri="https://trino.test.invalid/v1/statement/2/2",
                ),
            )
        # Only reached if the deadline race lets one hop through; terminate.
        return httpx.Response(200, json=statement_page(query_id=QID, state="FINISHED"))

    client = trino_client_factory(respond)
    result = client.run_query("SELECT 1", max_rows=100, timeout_s=1e-9)
    assert result["timed_out"] is True
    assert result["state"] == "RUNNING"
    # No pagination GET was issued; the only requests are the submit and the
    # best-effort cancel of the still-running query.
    assert all(request.method == "POST" for request in seen)
    assert len(seen) == 2
    assert "kill_query" in seen[1].content.decode()


def test_run_query_inband_error_raises_sanitized(trino_client_factory):
    def respond(request):
        return httpx.Response(
            200,
            json=statement_page(
                query_id=QID,
                state="FAILED",
                error={
                    "message": "line 1:9: mismatched input",
                    "errorCode": 1,
                    "errorName": "SYNTAX_ERROR",
                    "errorType": "USER_ERROR",
                    "failureInfo": {"stack": ["io.trino.x(Y.java:1)"]},
                },
            ),
        )

    client = trino_client_factory(respond)
    with pytest.raises(TrinoApiError) as excinfo:
        client.run_query("SELECT nonexistent_column FROM system.runtime.nodes")
    assert excinfo.value.kind == "statement"
    assert excinfo.value.details["errorName"] == "SYNTAX_ERROR"
    assert "failureInfo" not in excinfo.value.details


def test_run_query_http_error_propagates(trino_client_factory):
    def respond(request):
        return httpx.Response(503, json={"message": "starting"})

    client = trino_client_factory(respond)
    with pytest.raises(httpx.HTTPStatusError):
        client.run_query("SELECT 1")


def test_run_query_rejects_non_reads(trino_client_factory):
    seen = []
    client = trino_client_factory(_multi_page_handler([], seen))
    for statement in (
        "INSERT INTO t VALUES (1)",
        "CREATE TABLE x AS SELECT 1",
        "DROP TABLE t",
        "SET SESSION x = 1",
        "SELECT 1; SELECT 2",
    ):
        with pytest.raises((ValueError, RefusalError)):
            client.run_query(statement)
    assert seen == []


def test_run_query_foreign_next_uri_refused(trino_client_factory):
    seen = []

    def respond(request):
        seen.append(request)
        return httpx.Response(
            200,
            json=statement_page(
                query_id=QID,
                state="RUNNING",
                next_uri="https://evil.example.invalid/v1/statement/2/2",
                columns=["n"],
                data=[[1]],
            ),
        )

    client = trino_client_factory(respond)
    with pytest.raises(TrinoApiError) as excinfo:
        client.run_query("SELECT 1")
    assert excinfo.value.kind == "origin"
    assert len(seen) == 1  # the foreign URL was never fetched


def test_query_status_found_and_not_found(trino_client_factory):
    def respond(request):
        body = request.content.decode()
        assert "system.runtime.queries" in body
        assert f"'{QID}'" in body
        if "FOUND_CASE" in body:
            return httpx.Response(200, json=statement_page(state="FINISHED", data=[[]]))
        return httpx.Response(
            200,
            json=statement_page(
                state="FINISHED",
                columns=[
                    "query_id",
                    "state",
                    "user",
                    "source",
                    "resource_group_id",
                    "queued_time_ms",
                    "analysis_time_ms",
                    "planning_time_ms",
                    "created",
                    "started",
                    "last_heartbeat",
                    "end",
                    "error_type",
                    "error_code",
                ],
                data=[
                    [
                        QID,
                        "RUNNING",
                        "lane-test",
                        "trino-connector",
                        None,
                        12,
                        3,
                        40,
                        "2026-12-08 04:01:45 UTC",
                        "2026-12-08 04:01:45 UTC",
                        "2026-12-08 04:01:46 UTC",
                        None,
                        None,
                        None,
                    ]
                ],
            ),
        )

    client = trino_client_factory(respond)
    result = client.query_status(QID)
    assert result["found"] is True
    assert result["state"] == "RUNNING"
    assert result["user"] == "lane-test"
    assert result["queued_time_ms"] == 12

    # Not found: the server returns zero rows.
    empty_pages = [
        statement_page(query_id=QID, state="FINISHED", columns=["query_id"], data=[])
    ]
    seen = []
    empty_client = trino_client_factory(_multi_page_handler(empty_pages, seen))
    missing = empty_client.query_status("20261208_040145_00009_zzzzz")
    assert missing == {"query_id": "20261208_040145_00009_zzzzz", "found": False}


def test_query_status_rejects_bad_ids_before_request(trino_client_factory):
    seen = []
    client = trino_client_factory(_multi_page_handler([], seen))
    for bad in BAD_QUERY_IDS:
        with pytest.raises(RefusalError):
            client.query_status(bad)
    assert seen == []


def test_query_status_strips_surrounding_space(trino_client_factory):
    seen = []

    def respond(request):
        seen.append(request)
        return httpx.Response(
            200,
            json=statement_page(
                state="FINISHED",
                columns=["query_id", "state"],
                data=[[QID, "FINISHED"]],
            ),
        )

    client = trino_client_factory(respond)
    result = client.query_status("  " + QID + "  ")
    assert result["found"] is True
    assert QID in seen[0].content.decode()


def test_cancel_query_sends_kill_call(trino_client_factory):
    seen = []

    def respond(request):
        seen.append(request)
        body = request.content.decode()
        assert body.startswith("CALL system.runtime.kill_query(")
        assert f"query_id => '{QID}'" in body
        return httpx.Response(
            200,
            json=statement_page(
                query_id=QID,
                state="FINISHED",
                update_type="CALL",
                update_count=None,
            ),
        )

    client = trino_client_factory(respond)
    result = client.cancel_query(QID)
    assert result == {
        "query_id": QID,
        "cancelled": True,
        "state": "FINISHED",
        "update_type": "CALL",
    }
    assert len(seen) == 1


def test_cancel_query_reports_not_found(trino_client_factory):
    def respond(request):
        return httpx.Response(
            200,
            json=statement_page(
                state="FAILED",
                error={
                    "message": f"Target query not found: {QID}",
                    "errorCode": 5,
                    "errorName": "NOT_FOUND",
                    "errorType": "USER_ERROR",
                },
            ),
        )

    client = trino_client_factory(respond)
    with pytest.raises(TrinoApiError) as excinfo:
        client.cancel_query(QID)
    assert excinfo.value.details["errorName"] == "NOT_FOUND"


def test_cancel_query_rejects_bad_ids_before_request(trino_client_factory):
    seen = []
    client = trino_client_factory(_multi_page_handler([], seen))
    for bad in BAD_QUERY_IDS:
        with pytest.raises(RefusalError):
            client.cancel_query(bad)
    assert seen == []


@pytest.mark.parametrize("query_id", GOOD_QUERY_IDS + STRIPPED_VALID_QUERY_IDS)
def test_good_query_ids_pass_validation(query_id):
    from trino_connector.api.api_client_trino import validate_query_id

    assert validate_query_id(query_id) == query_id.strip()


def test_run_write_statement_returns_update_envelope(trino_client_factory):
    def respond(request):
        return httpx.Response(
            200,
            json=statement_page(
                query_id=QID,
                state="FINISHED",
                update_type="INSERT",
                update_count=7,
            ),
        )

    client = trino_client_factory(respond)
    result = client.run_write_statement("INSERT INTO t SELECT 1")
    assert result["update_type"] == "INSERT"
    assert result["update_count"] == 7
    assert result["rows"] == []
    assert result["truncated"] is False
