"""Adversarial corpus for the Trino statement classifier (CONN-TRINO-CONNECTOR-R008).

Every statement class, every disguise, and every fail-closed rejection the
write guard must handle — comments, CTEs, literals, quoted identifiers,
multi-statement payloads, case variants, EXPLAIN vs EXPLAIN ANALYZE, CTAS.
"""

import pytest

from trino_connector.statement_guard import (
    StatementClass,
    StatementGuardError,
    classify_statement,
    strip_literals_and_comments,
)

pytestmark = pytest.mark.spec("CONN-TRINO-CONNECTOR-R008")


READ_CASES = [
    "SELECT 1",
    "select * FROM system.runtime.nodes",
    "SeLeCt 1",
    "WITH x AS (SELECT 1) SELECT * FROM x",
    "SHOW CATALOGS",
    "show schemas from lakehouse",
    "SHOW CREATE TABLE memory.default.nonexistent",
    "DESCRIBE lakehouse.information_schema.tables",
    "DESC memory.default.t",
    "EXPLAIN SELECT 1",
    "explain (type distributed) select 1",
    "VALUES 1, 2, 3",
    "USE lakehouse.information_schema",
    "SELECT 'not a keyword: insert update delete' AS hidden",
    "SELECT 1 -- trailing comment with DROP TABLE inside",
    "/* block comment with INSERT INTO */ SELECT 1",
    "SELECT 1; ",
]

WRITE_CASES = [
    "INSERT INTO memory.default.t VALUES (1)",
    "insert into t select 1",
    "UPDATE t SET x = 1",
    "DELETE FROM t WHERE x = 1",
    "MERGE INTO t USING s ON t.id = s.id WHEN MATCHED THEN DELETE",
    "CREATE TABLE t AS SELECT 1",
    "create table x as with q as (select 1) select * from q",
]

DDL_CASES = [
    "CREATE TABLE t (a int)",
    "CREATE SCHEMA x",
    "DROP TABLE t",
    "ALTER TABLE t ADD COLUMN a int",
    "TRUNCATE TABLE t",
    "GRANT SELECT ON TABLE t TO ROLE x",
    "REVOKE DELETE ON TABLE t FROM ROLE x",
    "RENAME TABLE t TO t2",
    "COMMENT ON COLUMN t.a IS 'x'",
    "CALL system.runtime.kill_query(query_id => '20261208_000000_00001_abcd1')",
    "DENY SELECT ON TABLE t TO ROLE x",
]

ADMIN_CASES = [
    "SET SESSION TRANSACTION READ ONLY",
    "RESET SESSION",
    "START TRANSACTION",
    "COMMIT",
    "ROLLBACK",
    "SAVEPOINT x",
    "RELEASE SAVEPOINT x",
    "PREPARE x FROM 'SELECT 1'",
    "EXECUTE x",
    "DEALLOCATE PREPARE x",
    "ANALYZE memory.default.t",
    "REFRESH MATERIALIZED VIEW v",
]

REJECTED_CASES = [
    ("", "empty"),
    ("   ", "blank"),
    ("; ", "semicolon only"),
    ("SELECT 1; SELECT 2", "multi-statement"),
    ("SELECT 1; DROP TABLE t", "multi-statement with DDL"),
    ("FOO 1", "unclassifiable starter"),
    ("EXPLAIN", "bare EXPLAIN"),
    ("EXPLAIN ANALYZE", "bare EXPLAIN ANALYZE"),
    ("-- just a comment\n", "comment only"),
    ("/* nothing here */", "block comment only"),
]


@pytest.mark.parametrize("statement", READ_CASES)
def test_read_statements(statement):
    assert classify_statement(statement) is StatementClass.READ


@pytest.mark.parametrize("statement", WRITE_CASES)
def test_write_statements(statement):
    assert classify_statement(statement) is StatementClass.WRITE


@pytest.mark.parametrize("statement", DDL_CASES)
def test_ddl_statements(statement):
    assert classify_statement(statement) is StatementClass.DDL


@pytest.mark.parametrize("statement", ADMIN_CASES)
def test_admin_statements(statement):
    assert classify_statement(statement) is StatementClass.ADMIN


@pytest.mark.parametrize(
    "statement, reason",
    [(case[0], case[1]) for case in REJECTED_CASES],
    ids=[case[1] for case in REJECTED_CASES],
)
def test_rejected_statements(statement, reason):
    with pytest.raises(StatementGuardError):
        classify_statement(statement)


def test_ctas_is_write_but_plain_create_is_ddl():
    assert classify_statement("CREATE TABLE t AS SELECT 1") is StatementClass.WRITE
    assert classify_statement("CREATE TABLE t (a int)") is StatementClass.DDL
    assert classify_statement("CREATE VIEW v AS SELECT 1") is StatementClass.WRITE


def test_explain_analyze_classifies_by_inner_statement():
    # EXPLAIN ANALYZE executes its inner statement.
    assert classify_statement("EXPLAIN ANALYZE SELECT 1") is StatementClass.READ
    assert (
        classify_statement("EXPLAIN ANALYZE INSERT INTO t VALUES (1)")
        is StatementClass.WRITE
    )
    assert (
        classify_statement("EXPLAIN ANALYZE CREATE TABLE x AS SELECT 1")
        is StatementClass.WRITE
    )
    assert classify_statement("EXPLAIN ANALYZE DROP TABLE t") is StatementClass.DDL
    # Plain EXPLAIN only plans: safe even over a mutating shape? No — the
    # inner statement is still classified; a plain EXPLAIN of a write stays
    # a read of the plan, but the conservative classifier keeps the inner
    # class so callers cannot be surprised by EXPLAIN ANALYZE semantics.
    assert (
        classify_statement("EXPLAIN INSERT INTO t VALUES (1)") is StatementClass.WRITE
    )


def test_keywords_in_literals_cannot_steer_the_class():
    assert (
        classify_statement("SELECT 'DROP TABLE x' AS a, 'insert' AS b")
        is StatementClass.READ
    )
    assert (
        classify_statement('SELECT "delete" FROM "update" WHERE a = \'create\'')
        is StatementClass.READ
    )


def test_keywords_in_comments_cannot_steer_the_class():
    assert (
        classify_statement("-- INSERT INTO t VALUES (1)\nSELECT 1")
        is StatementClass.READ
    )
    assert classify_statement("/* DELETE FROM t */ SELECT 1") is StatementClass.READ
    # A comment cannot hide a second statement.
    assert classify_statement("SELECT 1 /* ; SELECT 2 */") is StatementClass.READ


def test_quoted_identifier_cannot_hide_a_second_statement():
    assert classify_statement('SELECT ";" AS sep') is StatementClass.READ


def test_mutating_keyword_inside_a_read_is_rejected():
    # Data-modifying CTE shapes and SELECT INTO are rejected even when the
    # first keyword is a read starter.
    with pytest.raises(StatementGuardError):
        classify_statement("WITH x AS (SELECT 1) INSERT INTO t SELECT * FROM x")
    with pytest.raises(StatementGuardError):
        classify_statement("SELECT 1 INTO x")


def test_show_create_table_stays_a_read():
    assert (
        classify_statement("SHOW CREATE TABLE memory.default.t") is StatementClass.READ
    )
    assert classify_statement("SHOW CREATE SCHEMA x") is StatementClass.READ


def test_strip_blanks_literals_comments_and_quotes():
    stripped = strip_literals_and_comments("SELECT 'a;b' /* c */ -- d\nFROM \"t\"")
    assert ";" not in stripped
    assert "FROM" in stripped
    assert stripped.count("SELECT") == 1


def test_oversized_statement_rejected():
    with pytest.raises(StatementGuardError):
        classify_statement("SELECT '" + "x" * 70_000 + "'")


def test_non_string_rejected():
    with pytest.raises(StatementGuardError):
        classify_statement(None)  # type: ignore[arg-type]
