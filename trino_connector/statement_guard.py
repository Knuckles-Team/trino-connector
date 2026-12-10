"""Trino statement classification and fail-closed write-gate boundary.

CONCEPT:TRINO-001. Adapted from the fleet's ``sql-mcp`` read-only gate for the
Trino dialect: string literals, quoted identifiers, and comments are blanked
before classification so keywords hidden inside them cannot steer the class;
one statement per call is enforced; and every classification failure is a
rejection, never a guess.

Classes (``StatementClass``):

* ``READ`` — SELECT, WITH (query-only CTEs), SHOW, DESCRIBE/DESC, EXPLAIN,
  VALUES, USE. ``SHOW CREATE ...`` stays a metadata read; ``EXPLAIN`` alone
  only plans.
* ``WRITE`` — INSERT, UPDATE, DELETE, MERGE, and ``CREATE ... AS SELECT``
  (CTAS), which executes a query to create an object.
* ``DDL`` — CREATE (non-CTAS), ALTER, DROP, TRUNCATE, GRANT, REVOKE, RENAME,
  COMMENT, CALL, DENY.
* ``ADMIN`` — session/operational control: SET, RESET, transaction control,
  PREPARE/EXECUTE/DEALLOCATE, ANALYZE, REFRESH. Never submittable through
  this connector's tools; the gate fails closed on it.

``EXPLAIN ANALYZE`` executes its inner statement, so it is classified by the
inner statement (``EXPLAIN ANALYZE INSERT ...`` is a WRITE). Anything whose
first significant keyword is not a known Trino statement starter — or any
multi-statement or empty payload — raises ``StatementGuardError``.
"""

from __future__ import annotations

import re
from enum import StrEnum

READ_STARTERS = frozenset(
    {
        "select",
        "with",
        "show",
        "describe",
        "desc",
        "explain",
        "values",
        "use",
    }
)

WRITE_STARTERS = frozenset({"insert", "update", "delete", "merge"})

DDL_STARTERS = frozenset(
    {
        "create",
        "alter",
        "drop",
        "truncate",
        "grant",
        "revoke",
        "rename",
        "comment",
        "call",
        "deny",
    }
)

ADMIN_STARTERS = frozenset(
    {
        "set",
        "reset",
        "start",
        "commit",
        "rollback",
        "release",
        "savepoint",
        "prepare",
        "execute",
        "deallocate",
        "analyze",
        "refresh",
    }
)

MUTATING_STARTERS = WRITE_STARTERS | DDL_STARTERS

# Tokens that create an object or move data even inside a read shape
# (SELECT ... INTO); Trino does not support them, and the gate rejects them
# anyway so a future grammar cannot turn a read into a write.
_FORBIDDEN_IN_READS = frozenset({"into"})

_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\(|\)|;")

_MAX_STATEMENT_CHARS = 65_536


class StatementClass(StrEnum):
    """The four statement classes the Trino gate recognizes."""

    READ = "read"
    WRITE = "write"
    DDL = "ddl"
    ADMIN = "admin"


class StatementGuardError(ValueError):
    """Raised when a statement violates the gate (empty, multi, unclassifiable)."""


def _consume_quoted(text: str, i: int, n: int, out: list[str]) -> int:
    """Blank a ``'``/``"`` literal (doubled-quote-escaped); *i* points at the opener."""
    quote = text[i]
    out.append(" ")
    i += 1
    while i < n:
        if text[i] == quote:
            if i + 1 < n and text[i + 1] == quote:
                out.append("  ")
                i += 2
                continue
            out.append(" ")
            i += 1
            break
        out.append(" " if text[i] != "\n" else "\n")
        i += 1
    return i


def _consume_line_comment(text: str, i: int, n: int, out: list[str]) -> int:
    """Blank a ``--`` comment through the line end; *i* points at the first dash."""
    while i < n and text[i] != "\n":
        out.append(" ")
        i += 1
    return i


def _consume_block_comment(text: str, i: int, n: int, out: list[str]) -> int:
    """Blank a ``/* ... */`` comment; *i* points at the opening slash."""
    out.append("  ")
    i += 2
    while i < n and text[i : i + 2] != "*/":
        out.append(" " if text[i] != "\n" else "\n")
        i += 1
    if i < n:
        out.append("  ")
        i += 2
    return i


def strip_literals_and_comments(sql: str) -> str:
    """Replace literals, quoted identifiers, and comments with spaces.

    Keeps offsets stable so keyword scanning cannot be fooled by SQL keywords
    embedded in strings, quoted identifiers, or comments.
    """
    out: list[str] = []
    i, n = 0, len(sql)
    while i < n:
        ch = sql[i]
        if ch in ("'", '"', "`"):
            i = _consume_quoted(sql, i, n, out)
        elif ch == "-" and sql[i : i + 2] == "--":
            i = _consume_line_comment(sql, i, n, out)
        elif ch == "/" and sql[i : i + 2] == "/*":
            i = _consume_block_comment(sql, i, n, out)
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _word_tokens(stripped_sql: str) -> list[str]:
    """Normalized word tokens of literal/comment-free SQL (punctuation dropped)."""
    return [
        match.group(0).lower()
        for match in _TOKEN_RE.finditer(stripped_sql)
        if match.group(0) not in ("(", ")", ";")
    ]


def _assert_single_statement(stripped: str) -> None:
    head, sep, tail = stripped.partition(";")
    if sep and tail.strip():
        raise StatementGuardError(
            "Multiple statements in one call are not allowed; send one statement "
            "per call."
        )
    if not head.strip():
        raise StatementGuardError("Empty SQL statement.")


ALL_STARTERS = READ_STARTERS | WRITE_STARTERS | DDL_STARTERS | ADMIN_STARTERS


def _classify_tokens(tokens: list[str]) -> StatementClass:
    """Classify one statement from its word tokens (already stripped)."""
    if not tokens:
        raise StatementGuardError("Empty SQL statement.")
    first = tokens[0]

    if first == "explain":
        # EXPLAIN alone only plans; EXPLAIN ANALYZE executes its inner
        # statement, so classify by the inner statement. Optional EXPLAIN
        # FORMAT options (for example "(TYPE DISTRIBUTED)") are skipped
        # until the statement itself begins.
        inner = tokens[1:]
        if inner and inner[0] == "analyze":
            inner = inner[1:]
        while inner and inner[0] not in ALL_STARTERS:
            inner = inner[1:]
        if not inner:
            raise StatementGuardError("EXPLAIN without a statement to explain.")
        if inner[0] == "explain":
            return _classify_tokens(inner)
        return _classify_create(inner)

    return _classify_create(tokens)


def _starter(keyword: str) -> StatementClass:
    if keyword in READ_STARTERS:
        return StatementClass.READ
    if keyword in WRITE_STARTERS:
        return StatementClass.WRITE
    if keyword in DDL_STARTERS:
        return StatementClass.DDL
    if keyword in ADMIN_STARTERS:
        return StatementClass.ADMIN
    raise StatementGuardError(
        f"Unclassifiable statement: first keyword {keyword.upper()!r} is not a "
        "recognized Trino statement starter."
    )


def _classify_create(tokens: list[str]) -> StatementClass:
    """CREATE ... AS SELECT/WITH is a WRITE (CTAS); every other CREATE is DDL."""
    if tokens[0] == "create":
        for index in range(1, len(tokens) - 1):
            if tokens[index] == "as" and tokens[index + 1] in ("select", "with"):
                return StatementClass.WRITE
        return StatementClass.DDL
    return _starter(tokens[0])


def _assert_read_clean(tokens: list[str]) -> None:
    """Reject mutating or object-creating keywords at any depth inside a read.

    ``SHOW CREATE TABLE/SCHEMA/CATALOG`` is a metadata read and is the one
    allowed appearance of a mutating keyword.
    """
    show_create = tokens[:2] == ["show", "create"]
    for position, token in enumerate(tokens):
        if token in _FORBIDDEN_IN_READS:
            raise StatementGuardError(
                "'INTO' is not allowed in a read statement (SELECT ... INTO "
                "creates objects)."
            )
        if token in MUTATING_STARTERS and not (show_create and position == 1):
            raise StatementGuardError(
                f"Keyword {token.upper()!r} is not allowed inside a read statement."
            )


def classify_statement(sql: str) -> StatementClass:
    """Classify one Trino statement; raise ``StatementGuardError`` on any doubt.

    The single classification boundary for the connector: blank literals,
    quoted identifiers, and comments; enforce one non-empty statement; then
    classify by first significant keyword with ``EXPLAIN ANALYZE`` seeing
    through to its inner statement and CTAS classified as a WRITE.
    """
    if not isinstance(sql, str):
        raise StatementGuardError("A statement must be a string.")
    if len(sql) > _MAX_STATEMENT_CHARS:
        raise StatementGuardError(
            f"Statement exceeds the {_MAX_STATEMENT_CHARS} character limit."
        )
    stripped = strip_literals_and_comments(sql)
    _assert_single_statement(stripped)
    tokens = _word_tokens(stripped)
    statement_class = _classify_tokens(tokens)
    if statement_class is StatementClass.READ:
        _assert_read_clean(tokens)
    return statement_class
