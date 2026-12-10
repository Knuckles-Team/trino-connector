"""The write-gate matrix through the real MCP stack (CONN-TRINO-CONNECTOR-R009).

Every combination of statement class, ``confirm``, and the server-side
``TRINO_CONNECTOR_ALLOW_WRITES`` switch, verified end to end: gate rejections must
never reach the transport, and only confirm=true with the switch enabled may
submit. The switch is read from the environment at call time, so flipping it
between two calls must change behavior with no restart.
"""

import httpx
import pytest

from tests.conftest import call_tool, result_payload, statement_page

pytestmark = pytest.mark.spec("CONN-TRINO-CONNECTOR-R009")


QID = "20261208_000000_00001_abcd1"

WRITE_SQL = "INSERT INTO memory.default.t VALUES (1)"
DDL_SQL = "CREATE TABLE memory.default.new_t (a int)"
READ_SQL = "SELECT 1"
ADMIN_SQL = "SET SESSION TRANSACTION READ ONLY"


def _counting_handler(pages_by_marker=None, *, unexpected=True):
    """A transport handler that records requests and serves scripted pages."""
    seen = []

    def respond(request):
        seen.append(request)
        body = request.content.decode() if request.content else ""
        if pages_by_marker:
            for marker, page in pages_by_marker.items():
                if marker in body:
                    return httpx.Response(200, json=page)
        if unexpected:
            raise AssertionError(f"gate rejection must not reach the server: {body}")
        return httpx.Response(200, json=statement_page(state="FINISHED"))

    respond.seen = seen
    return respond


async def test_write_without_confirm_is_rejected(trino_tool_server, monkeypatch):
    server, state = trino_tool_server
    state["handler"] = _counting_handler()
    result = await call_tool(
        server, "trino_run_statement", {"statement": WRITE_SQL, "confirm": False}
    )
    payload = result_payload(result)
    assert payload["error"]["code"] == "confirm_required"
    assert state["handler"].seen == []


async def test_write_with_confirm_but_switch_off_is_rejected(trino_tool_server):
    server, state = trino_tool_server
    state["handler"] = _counting_handler()
    result = await call_tool(
        server, "trino_run_statement", {"statement": WRITE_SQL, "confirm": True}
    )
    payload = result_payload(result)
    assert payload["error"]["code"] == "write_switch_disabled"
    # confirm=true never overrides the server switch.
    assert state["handler"].seen == []


async def test_write_with_confirm_and_switch_enabled_submits(
    trino_tool_server, monkeypatch
):
    server, state = trino_tool_server
    monkeypatch.setenv("TRINO_CONNECTOR_ALLOW_WRITES", "true")
    state["handler"] = _counting_handler(
        {
            "INSERT": statement_page(
                query_id=QID, state="FINISHED", update_type="INSERT", update_count=1
            )
        }
    )
    result = await call_tool(
        server, "trino_run_statement", {"statement": WRITE_SQL, "confirm": True}
    )
    payload = result_payload(result)
    assert payload["update_type"] == "INSERT"
    assert payload["update_count"] == 1
    assert len(state["handler"].seen) == 1
    assert state["handler"].seen[0].headers["X-Trino-User"] == "lane-test"


async def test_switch_is_read_at_call_time(trino_tool_server, monkeypatch):
    server, state = trino_tool_server
    state["handler"] = _counting_handler(
        {"INSERT": statement_page(query_id=QID, state="FINISHED", update_type="INSERT")}
    )
    # Switch off: rejected even with confirm.
    rejected = await call_tool(
        server, "trino_run_statement", {"statement": WRITE_SQL, "confirm": True}
    )
    assert result_payload(rejected)["error"]["code"] == "write_switch_disabled"
    # Flip the switch; the next call submits without a restart.
    monkeypatch.setenv("TRINO_CONNECTOR_ALLOW_WRITES", "true")
    accepted = await call_tool(
        server, "trino_run_statement", {"statement": WRITE_SQL, "confirm": True}
    )
    assert result_payload(accepted)["update_type"] == "INSERT"
    assert len(state["handler"].seen) == 1


@pytest.mark.parametrize(
    "statement, code",
    [
        (READ_SQL, "statement_not_writable"),
        (ADMIN_SQL, "statement_class_not_submittable"),
    ],
)
async def test_non_writable_classes_never_submit(
    trino_tool_server, monkeypatch, statement, code
):
    server, state = trino_tool_server
    # Even with confirm AND the switch enabled, the class gate holds.
    monkeypatch.setenv("TRINO_CONNECTOR_ALLOW_WRITES", "true")
    state["handler"] = _counting_handler()
    result = await call_tool(
        server, "trino_run_statement", {"statement": statement, "confirm": True}
    )
    payload = result_payload(result)
    assert payload["error"]["code"] == code
    assert state["handler"].seen == []


async def test_unclassifiable_statement_is_rejected(trino_tool_server, monkeypatch):
    server, state = trino_tool_server
    monkeypatch.setenv("TRINO_CONNECTOR_ALLOW_WRITES", "true")
    state["handler"] = _counting_handler()
    result = await call_tool(
        server,
        "trino_run_statement",
        {"statement": "SELECT 1; DROP TABLE t", "confirm": True},
    )
    payload = result_payload(result)
    assert payload["error"]["code"] == "statement_rejected"
    assert state["handler"].seen == []


async def test_run_query_rejects_writes(trino_tool_server, monkeypatch):
    server, state = trino_tool_server
    monkeypatch.setenv("TRINO_CONNECTOR_ALLOW_WRITES", "true")
    state["handler"] = _counting_handler()
    result = await call_tool(server, "trino_run_query", {"statement": WRITE_SQL})
    payload = result_payload(result)
    assert payload["error"]["code"] == "statement_not_read"
    assert payload["error"]["class"] == "write"
    assert state["handler"].seen == []


async def test_ddl_submits_through_gated_path(trino_tool_server, monkeypatch):
    server, state = trino_tool_server
    monkeypatch.setenv("TRINO_CONNECTOR_ALLOW_WRITES", "true")
    state["handler"] = _counting_handler(
        {
            "CREATE": statement_page(
                query_id=QID, state="FINISHED", update_type="CREATE_TABLE"
            )
        }
    )
    result = await call_tool(
        server, "trino_run_statement", {"statement": DDL_SQL, "confirm": True}
    )
    payload = result_payload(result)
    assert payload["update_type"] == "CREATE_TABLE"
    assert len(state["handler"].seen) == 1


async def test_cancel_requires_confirm(trino_tool_server):
    server, state = trino_tool_server
    state["handler"] = _counting_handler()
    result = await call_tool(
        server, "trino_cancel_query", {"query_id": QID, "confirm": False}
    )
    payload = result_payload(result)
    assert payload["error"]["code"] == "confirm_required"
    assert state["handler"].seen == []


async def test_cancel_with_confirm_is_lifecycle_not_write_gated(
    trino_tool_server, monkeypatch
):
    server, state = trino_tool_server
    # The write switch is OFF, yet cancel must still work: lifecycle, not data write.
    monkeypatch.delenv("TRINO_CONNECTOR_ALLOW_WRITES", raising=False)
    state["handler"] = _counting_handler(
        {
            "kill_query": statement_page(
                query_id=QID, state="FINISHED", update_type="CALL"
            )
        }
    )
    result = await call_tool(
        server, "trino_cancel_query", {"query_id": QID, "confirm": True}
    )
    payload = result_payload(result)
    assert payload["cancelled"] is True
    assert "kill_query" in state["handler"].seen[0].content.decode()
