# CONN-TRINO-CONNECTOR — Trino query-engine connector

Owner: trino-connector. Cross-repo IDs: none. The fleet's generic SQL surface is owned by
sql-mcp under the `CONN-SQL-MCP-` prefix; this repository owns the Trino-specific
surface and the boundary is recorded as `CONN-TRINO-CONNECTOR-R011`.

## Delivery mapping

Component: Connector integration
References: [Connector SDK](https://github.com/Knuckles-Team/scion-sdk/tree/main/specs)
Code: ../../trino_connector/auth.py ../../trino_connector/api/api_client_base.py ../../trino_connector/api/api_client_trino.py ../../trino_connector/statement_guard.py ../../tests/test_auth.py ../../tests/test_auth_modes.py ../../tests/test_api_wrapper.py ../../trino_connector/mcp_server.py ../../trino_connector/mcp/mcp_trino.py ../../trino_connector/kg_ingest.py ../../tests/test_trino_connector_validation.py ../../tests/test_kg_ingest.py ../../tests/test_statement_guard.py ../../tests/test_write_gate.py ../../scripts/generate_tool_schemas.py

## User Scenarios & Testing

### User Story 1 - Governed Trino access (Priority: P1)

As a platform operator, I want agents to reach Trino through one governed boundary,
so that credentials, transport limits, and write authority stay server-side and every
operation is a typed, testable tool.

**Acceptance Scenarios**:

1. **Given** a server configured with `TRINO_CONNECTOR_*` settings, **When** a caller invokes any tool, **Then** the client is built from the server-side identity and the call stays inside the origin, TLS, deadline, and response-size limits.
2. **Given** the served connector package, **When** the console script starts, **Then** the server exposes the twelve typed tools plus the packaged prompts, skills, ontology, and manifest.
3. **Given** the repository tree, **When** the contract gate runs, **Then** retired imports and retired settings are rejected before any code runs.
4. **Given** `TRINO_CONNECTOR_AUTH_MODE` set to a supported mode, **When** a caller invokes any tool, **Then** the outbound request carries that mode's exact credential headers, and a misconfiguration refuses with one named code before any request leaves the process.

### User Story 2 - A safe distributed-SQL surface (Priority: P2)

As an analyst, I want to browse federated catalogs and run read-only queries with a
visible lifecycle, so that I can explore data without being able to mutate it by accident.

**Acceptance Scenarios**:

1. **Given** a validated catalog identifier, **When** a caller browses schemas, tables, columns, or statistics, **Then** the tool returns the rows from the metadata catalogs and `information_schema`, with identifiers rejected before any request.
2. **Given** a READ statement, **When** a caller runs `trino_run_query`, **Then** the connector polls the statement cursor to a terminal state inside the row cap and deadline, and reports in-band and HTTP errors sanitized.
3. **Given** a WRITE or DDL statement, **When** a caller submits it through `trino_run_statement`, **Then** it is refused unless the call carries `confirm=true` and the server-side `TRINO_CONNECTOR_ALLOW_WRITES` switch is enabled.

### User Story 3 - Cluster introspection (Priority: P3)

As an operator, I want server, node, and query-state visibility, so that I can verify
the engine standing behind the connector without leaving the served surface.

**Acceptance Scenarios**:

1. **Given** a reachable coordinator, **When** a caller invokes the cluster tools, **Then** the tool returns the `/v1/info` server identity, the node census from `system.runtime.nodes`, or the composed cluster summary.

## Edge Cases

- A non-READ statement on the read path is refused before submission (`STATEMENT_NOT_READ`).
- Multi-statement payloads, empty statements, and unclassifiable input are refused by the classifier; keywords hidden in literals, quoted identifiers, or comments cannot steer the class.
- In-band Trino error objects carry Java stack text; the connector sanitizes and bounds them, and stack text never leaves the process.
- Redirects, off-origin requests, and TLS-verification downgrades are refused by the bounded transport.
- A status or cancel call for an unknown or already-terminal query id reports not-found instead of failing opaquely.
- A missing `TRINO_CONNECTOR_BASE_URL`, or a missing `TRINO_CONNECTOR_USER` outside the default `none` mode, fails client construction before any request leaves the process.
- An unknown `TRINO_CONNECTOR_AUTH_MODE` value refuses with `AUTH_MODE_UNKNOWN` before any request leaves the process.
- `kerberos` mode authenticates with SPNEGO Negotiate through the SDK Kerberos helper; an incomplete configuration, or an installed scion-sdk release without the helper, refuses with one named code before any request is sent, and no stack trace surfaces.
- In `none` mode with no `TRINO_CONNECTOR_USER`, requests carry neither an `Authorization` nor an `X-Trino-User` header.
- A resolved secret never appears in a refusal message, a log record, or a repr; refusals name only settings.
- A response without a content length is still bounded by the streaming response cap.

## Requirements

- **FR-001**: The connector resolves credential references server-side at client construction; tool parameters never carry credentials. Rows: `CONN-TRINO-CONNECTOR-R001`, `CONN-TRINO-CONNECTOR-R012`.
- **FR-002**: Every request and response passes the bounded transport: origin, TLS, deadline, redirect, and response-size limits. Rows: `CONN-TRINO-CONNECTOR-R002`.
- **FR-003**: The served server exposes the twelve typed tools through the SDK server factory and the package registrar. Rows: `CONN-TRINO-CONNECTOR-R003`.
- **FR-004**: The server publishes packaged prompts, skills, ontology, and its manifest through native MCP primitives. Rows: `CONN-TRINO-CONNECTOR-R004`.
- **FR-005**: Authorized source observations are mapped to typed changes and submitted through the shared ingest service. Rows: `CONN-TRINO-CONNECTOR-R005`.
- **FR-006**: Read-only browse operations cover catalogs, schemas, tables, columns, and statistics with validated identifiers. Rows: `CONN-TRINO-CONNECTOR-R006`.
- **FR-007**: Read queries run under a bounded row and deadline envelope with cursor polling, status, and confirm-gated cancel. Rows: `CONN-TRINO-CONNECTOR-R007`.
- **FR-008**: Every statement classifies as exactly one of READ, WRITE, DDL, or ADMIN, failing closed on ambiguity. Rows: `CONN-TRINO-CONNECTOR-R008`.
- **FR-009**: WRITE and DDL submission requires explicit `confirm=true` plus the server-side `TRINO_CONNECTOR_ALLOW_WRITES` switch; the switch is never a per-call override. Rows: `CONN-TRINO-CONNECTOR-R009`.
- **FR-010**: Read-only cluster tools report server info, the node census, and a composed cluster summary. Rows: `CONN-TRINO-CONNECTOR-R010`.
- **FR-011**: This package owns the Trino-specific surface; the generic SQL surface stays with sql-mcp and no cross-import exists. Rows: `CONN-TRINO-CONNECTOR-R011`.
- **FR-012**: The repository statically rejects retired connector imports and retired settings. Rows: `CONN-TRINO-CONNECTOR-R013`.
- **FR-013**: `TRINO_CONNECTOR_AUTH_MODE` selects the outbound authentication scheme; the default `none` sends no `Authorization` header; per-caller delegation keeps precedence. Rows: `CONN-TRINO-CONNECTOR-R014`, `CONN-TRINO-CONNECTOR-R015`, `CONN-TRINO-CONNECTOR-R016`, `CONN-TRINO-CONNECTOR-R017`, `CONN-TRINO-CONNECTOR-R018`, `CONN-TRINO-CONNECTOR-R019`, `CONN-TRINO-CONNECTOR-R020`, `CONN-TRINO-CONNECTOR-R021`.

## Success Criteria

- **SC-001**: The bound test suite passes with a mocked transport, with no test reaching a live engine. Rows: `CONN-TRINO-CONNECTOR-R002`, `CONN-TRINO-CONNECTOR-R006`, `CONN-TRINO-CONNECTOR-R007`.
- **SC-002**: Every served tool schema is free of credential-like parameters under a full schema walk. Rows: `CONN-TRINO-CONNECTOR-R012`.
- **SC-003**: No WRITE or DDL statement reaches the wire without both gates; the adversarial classifier corpus rejects every ambiguous payload. Rows: `CONN-TRINO-CONNECTOR-R008`, `CONN-TRINO-CONNECTOR-R009`.
- **SC-004**: The live tool contracts and packaged content inventory validate under the schema check without invoking vendor operations. Rows: `CONN-TRINO-CONNECTOR-R003`, `CONN-TRINO-CONNECTOR-R004`.
- **SC-005**: Every mode's recorded request carries its exact headers, the default mode carries no `Authorization` header, and every misconfiguration refuses with a named code. Rows: `CONN-TRINO-CONNECTOR-R014`, `CONN-TRINO-CONNECTOR-R015`, `CONN-TRINO-CONNECTOR-R016`, `CONN-TRINO-CONNECTOR-R017`, `CONN-TRINO-CONNECTOR-R018`, `CONN-TRINO-CONNECTOR-R019`, `CONN-TRINO-CONNECTOR-R020`, `CONN-TRINO-CONNECTOR-R021`.

## Assumptions

- The target engine is Trino 476; wire facts were pinned against a live coordinator (see [research.md](research.md)).
- The SDK bounded client replaces the official Trino client; no direct vendor dependency is introduced.
- Deployment, credential issuance, and engine administration are owned outside this repository.

## Non-goals

This specification grants no service access, credential creation, deployment, or approval exception.
The connector must not implement a graph engine, independent policy authority, or duplicate SDK runtime.
The connector must not duplicate the fleet's generic SQL surface.

## Why a new spec

The scaffold emits the repository's first capability specification.
No existing specification occurs in this newly generated source tree.
An existing repository must reconcile this capability with its current owner before adopting the generated files.

## Specification set

See [requirements.md](requirements.md), [plan.md](plan.md), and [test-spec.md](test-spec.md).
Existing test references identify verification targets. They do not establish delivery.
