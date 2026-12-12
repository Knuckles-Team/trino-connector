# CONN-TRINO-CONNECTOR — Implementation plan

Governing spec: [spec.md](spec.md). Rows: [requirements.md](requirements.md).

## Summary

The connector wraps the Trino HTTP statement API as one governed MCP surface: twelve
typed tools for catalog browse, bounded read-only queries with a cursor lifecycle,
confirm-gated WRITE/DDL submission, and cluster information. The live caller is an
MCP client served by the SDK console script. The existing owner of reusable runtime is
the connector SDK (`scion-sdk`); the reuse candidates found by searching the SDK first
were the `Connector` declaration, the bounded `ApiClientBase` transport contract, and
the packaged-content and readiness contracts. No vendor client library is introduced;
the official Trino client was rejected because it bypasses the SDK's bounded transport
(see [research.md](research.md), Alternatives).

## Technical Context

- **Language/Version**: Python `>=3.12,<3.15` (developed and gated on CPython 3.12).
- **Primary Dependencies**: `scion-sdk[mcp]>=0.15.1,<0.16` (Connector, server factory, bounded httpx transport, content and readiness contracts); `httpx` and `mcp` arrive through the SDK; pytest with pytest-asyncio for tests; ruff for lint.
- **Storage**: none — the package persists nothing; query state lives in the Trino engine and cursors are caller-held.
- **Testing**: pytest over a mocked transport; every row names a bound test (`tests/`); the schema generator and contract gate run as live checks without vendor calls.
- **Target Platform**: Linux container; the package is served by the SDK CLI entry point.
- **Project Type**: connector — an MCP server package over a vendor HTTP API.
- **Performance Goals**: no throughput target; the enforced bounds are the response-size cap, the response deadline, and the query row/deadline envelope.
- **Constraints**: Trino 476 wire facts (raw SQL body on `/v1/statement`, required `X-Trino-User` identity header, anonymous `/v1/info`, no anonymous node/cluster endpoints); no TLS-verification bypass; the write switch defaults off.
- **Scale/Scope**: twelve tools, twenty-one specification rows, one repository; read-mostly surface with one gated write path and one mode-selected authentication boundary.

## Constitution Check

- Spec standard (one owning spec per capability, computed states, `Spec:` trailers): pass — this tree is the repository's one capability spec; `status.json` is generated and untracked.
- Ecosystem boundaries (which repository owns which requirement): pass — Trino-specific surface lives here; the generic SQL surface stays with sql-mcp; the boundary is row `CONN-TRINO-CONNECTOR-R011`.
- Wording standard (sentences of 20 words or fewer with `must`, `should`, or `may`): pass — spec prose follows the standard; clause text in rows states observable behaviour.
- Repository article R-I (writes fail closed): pass — the classifier and the confirm/switch gate refuse ambiguity and absence; no per-call override exists.
- Repository article R-II (credentials stay server-side): pass — no tool parameter carries a credential; resolution happens only at client construction.
- Repository article R-III (bounded transport, sanitized errors): pass — origin, TLS, deadline, size, and redirect limits are enforced in the base client; upstream stacks are sanitized.

## Project Structure

```text
trino-connector/
├── trino_connector/                      # existing — the package
│   ├── __init__.py                 # existing — the one Connector declaration
│   ├── auth.py                     # existing — server-side reference resolution
│   ├── statement_guard.py          # existing — READ/WRITE/DDL/ADMIN classifier
│   ├── kg_ingest.py                # existing — typed source observations
│   ├── mcp_server.py               # existing — readiness + registrar binding
│   ├── mcp/mcp_trino.py            # existing — the twelve typed tools
│   ├── api/api_client_base.py      # existing — bounded transport envelope
│   ├── api/api_client_trino.py     # existing — Trino statement API mapping
│   ├── connector_contracts.py      # existing — served surface contracts
│   ├── connector_sources.py        # existing — source declarations
│   ├── ontology/trino.ttl          # existing — ontology core rollup
│   ├── prompts/  skills/           # existing — packaged content
│   └── connector_manifest.yml      # existing — owner-certification stub
├── scripts/
│   ├── generate_tool_schemas.py    # existing — live schema + content check
│   └── check_connector_contract.py # existing — repository contract gate
├── tests/                          # existing — bound tests (mocked transport)
├── specs/trino-connector/                # existing — this spec tree
│   ├── checklists/requirements.md  # existing — filled quality checklist
│   └── status.json                 # generated, untracked, gitignored
├── .specify/
│   ├── memory/constitution.md       # new — one-page constitution
│   └── templates/                  # existing — vended by pipelines, not edited
└── pyproject.toml                  # existing — pins, entry point, tool config
```

## Phase 0: Research

Unknowns existed and were resolved before implementation:

- Which Trino endpoints the target version exposes anonymously — resolved by live
  probe: `/v1/info` answers anonymously, `/v1/node` returns 401, `/v1/cluster`
  returns 404, so the connector composes the census from statements.
- Whether the official `trino` client satisfies the bounded-transport contract —
  resolved: it does not; the SDK base client is used instead.
- How the classifier must treat literals, quoted identifiers, comments, and
  `EXPLAIN ANALYZE` — resolved by the adversarial corpus in the guard tests.

Findings, citations, the assumptions ledger, the gap sweep, and the contradiction
scopes are recorded in [research.md](research.md).

## Phase 1: Design

- Owner: the `trino-connector` package owns the Trino surface, the classifier, and the
  write gate; the SDK owns transport, auth plumbing, server factory, and ingest types;
  pipelines owns the gates. No ownership is shared inside one file.
- Cohesion: one module per concern — `auth.py` (resolution), `api/` (transport and
  vendor mapping), `statement_guard.py` (classification), `mcp/` (tool surface),
  `kg_ingest.py` (observations). Tools hold no transport logic.
- Dependency direction: tools → API client → SDK base client → network; tools →
  classifier before any submit path; nothing in the SDK imports this package. The
  boundary to sql-mcp is one-directional: no import in either direction.
- Interface depth: none — the package reuses the SDK's `Connector`, server factory,
  and bounded client base; the only new surface is the row-scoped Trino mapping and
  the pure classifier function.
- Special cases: `EXPLAIN ANALYZE` classifies by its inner statement; `CREATE ... AS
  SELECT` is WRITE; cancel is lifecycle management, not a data write; in-band error
  objects are sanitized before they leave the process; the `none` authentication mode
  sends no `Authorization` header; `kerberos` refuses with a named code until a later
  row implements it; per-caller delegation keeps precedence over the static mode.
- State: the server holds no state between requests; the only mutable handle is the
  caller-held query cursor; the query lifecycle is modelled in `data-model.md`.
- Environment: configuration arrives only as server-side `TRINO_CONNECTOR_*` settings;
  the authentication mode (`TRINO_CONNECTOR_AUTH_MODE`) defaults to `none`; credentials
  stay secret references; the write switch defaults off; TLS verification is never
  disabled; a misconfigured mode refuses with one named `AuthModeError` code and a
  message that names settings, never secret values.

## Phase 2: Task approach

`tasks.md` is generated from the rows in producer-first order: the credential and
transport producers (R001, R002) and the classifier (R008) land before the tools that
consume them; the registration row (R003) precedes the served-surface rows (R004,
R006, R007, R009–R012). Tasks marked `[P]` are independent of each other and may run
in parallel; each task names its row and its bound test. The boundary row (R011) and
the stale-import row (R013) are gate-shaped and land with the surface they police.
The authentication rows (R014–R021) land on the credential producer (R001): the mode
dispatch ships with the per-mode header proofs and the served-tool wiring proof.

## Complexity Tracking

none — the Constitution Check passed on every principle; no violation is carried here.

## Build contract

The change must meet these real gates, with their exact repository commands:

- Tests: `python -m pytest tests -q` — all tests pass over the mocked transport.
- Lint: `ruff check .` — clean; no rule is silenced to pass.
- Schemas: `python scripts/generate_tool_schemas.py --check` — live tool contracts
  and the packaged content inventory validate without vendor calls.
- Repository contract: `python scripts/check_connector_contract.py . --package trino_connector` —
  the served surface standard and the stale-import rejection pass.
- Pinned gates: `pre-commit run --all-files` and
  `pre-commit run --hook-stage pre-push --all-files` — every hook passes; the
  spec-standard, spec-status, and connector hooks are part of this set.
- No scanner is skipped, scoped down, or weakened to pass; forward fixes replace any
  ignore list.

## Production caller chain

Entry: the console script `trino-connector = "scion_sdk.cli:serve"` (`pyproject.toml:30`)
serves the one `Connector` declared in `trino_connector/__init__.py:68`. The SDK builds the
server, binds readiness (`trino_connector/mcp_server.py:12`), and registers the tools through
`register_trino_tools` (`trino_connector/mcp/mcp_trino.py:97`). A tool call resolves the
client through `get_client` (`trino_connector/auth.py:246`), which dispatches the
configured authentication mode, reaches the vendor mapping
(`trino_connector/api/api_client_trino.py:124`) over the bounded base transport
(`trino_connector/api/api_client_base.py:65`), and submit paths cross the classifier
(`trino_connector/statement_guard.py:259`) before the wire. The effect boundary is the
Trino engine; ingest observations end at the shared service's `submit`
(`trino_connector/kg_ingest.py:42`). Obsolete paths already deleted: the committed central
`docker/Dockerfile`, `docker/debug.Dockerfile`, `docker/mcp.compose.yml`,
`scripts/security_sanitizer.py`, `.codespellignore`, `.bumpversion.cfg`, the old
prompt JSONs, and `trino_connector/main_agent.json`.

## Cross-repo seams

none — the sql-mcp boundary is an ownership boundary recorded in row
`CONN-TRINO-CONNECTOR-R011`, not a wire contract: no request or response crosses between
the two packages, and no cross-import exists in either direction.
