# CONN-TRINO-CONNECTOR — Research

Governing specification: [spec.md](spec.md). Findings, citations, and open-item
closures for the rows in [requirements.md](requirements.md).

## Grounding

- `trino_connector/api/api_client_base.py:65` — ApiClientBase enforces origin, TLS, deadline, redirect, and response-size limits before external data returns (CONN-TRINO-CONNECTOR-R002).
- `trino_connector/auth.py:246` — get_client resolves server-side references only at client construction (CONN-TRINO-CONNECTOR-R001, CONN-TRINO-CONNECTOR-R012).
- `trino_connector/auth.py:229` — _build_auth dispatches the configured mode and raises one named AuthModeError refusal (CONN-TRINO-CONNECTOR-R014).
- `trino_connector/statement_guard.py:259` — classify_statement assigns exactly one class and fails closed on ambiguity (CONN-TRINO-CONNECTOR-R008).
- `trino_connector/mcp/mcp_trino.py:165` — trino_run_query drives cursor polling inside the row and deadline envelope (CONN-TRINO-CONNECTOR-R007).
- `trino_connector/mcp/mcp_trino.py:255` — trino_run_statement gates confirm and the server switch before submission (CONN-TRINO-CONNECTOR-R009).
- `trino_connector/mcp/mcp_trino.py:97` — register_trino_tools binds the twelve typed tools through the SDK registrar (CONN-TRINO-CONNECTOR-R003).
- `trino_connector/kg_ingest.py:42` — ingest_records maps each record and calls the shared service's submit (CONN-TRINO-CONNECTOR-R005).
- `trino_connector/__init__.py:68` — the one Connector declaration the console script serves (CONN-TRINO-CONNECTOR-R003).
- `pyproject.toml:30` — the console script resolves the SDK serve entry point (CONN-TRINO-CONNECTOR-R003).
- `scripts/generate_tool_schemas.py:94` — the generator reads the live tool list and validates the packaged content inventory (CONN-TRINO-CONNECTOR-R004).
- Wire facts probed against a live Trino 476 coordinator during development: the statement API takes a raw SQL body; the identity header is required and missing identity answers 401; the info endpoint answers anonymously; the node and cluster REST endpoints answer 401 and 404; in-band errors carry Java stack text that must be sanitized (CONN-TRINO-CONNECTOR-R010).

## Assumptions

- A-1: The target engine is Trino 476. Status: resolved-by-fact CONN-TRINO-CONNECTOR-R010. Decision: pin the wire contract to the probed 476 behaviour and treat endpoint drift as a version change.
- A-2: The official trino client library is not needed. Status: decided D-1. Decision: use the SDK bounded base-client transport; the SDK owns httpx and its limits.
- A-3: Write authority stays server-side. Status: decided D-2. Decision: TRINO_CONNECTOR_ALLOW_WRITES defaults off; every write call carries confirm=true; no per-call override exists.
- A-4: The SDK tool registrar no longer passes a request-context object into tools. Status: resolved-by-fact `trino_connector/mcp/mcp_trino.py:97`. Decision: tools take explicit typed parameters only and resolve the client through `get_client` inside their own call path, so a named auth refusal renders as an error payload instead of an opaque dependency failure.
- A-5: The target version exposes no anonymous node or cluster endpoint. Status: resolved-by-fact CONN-TRINO-CONNECTOR-R010. Decision: compose the census from the info endpoint and the node statement; never depend on the anonymous endpoints.
- A-6: The fleet's generic SQL connector does not own Trino-specific surface. Status: decided D-3. Decision: this package owns Trino browse, lifecycle, and cluster surface; the boundary is recorded as CONN-TRINO-CONNECTOR-R011.
- A-7: A pure-Python Kerberos mode is not available from the SDK or the connector's dependency set. Status: decided D-4. Decision: the `kerberos` mode looks the SDK Kerberos helper (`scion_sdk.auth.kerberos`) up lazily and builds the mode from it when the installed scion-sdk carries it; against a release without the helper it refuses with the named not-implemented code, so activation follows the SDK release (CONN-TRINO-CONNECTOR-R019).

## Decisions

- D-1: The SDK bounded base-client transport replaces the official trino client; the rejection is recorded under Alternatives.
- D-2: The write switch defaults off and confirmation is per call; both gates must agree before a WRITE or DDL statement reaches the wire.
- D-3: Trino-specific surface belongs to this repository; the generic SQL surface stays with sql-mcp under its own row prefix.
- D-4: The kerberos mode refuses by name instead of pulling native GSSAPI dependencies into the connector; the refusal is a specification row until the SDK owns a helper.

## Gap sweep

- crud: CONN-TRINO-CONNECTOR-R006, CONN-TRINO-CONNECTOR-R007, CONN-TRINO-CONNECTOR-R009, CONN-TRINO-CONNECTOR-R010 — reads are the primary surface; the single write path is gated.
- consumers: CONN-TRINO-CONNECTOR-R003, CONN-TRINO-CONNECTOR-R011 — served tools are the consumption surface; generic SQL consumers stay with the fleet's generic connector.
- config: CONN-TRINO-CONNECTOR-R001, CONN-TRINO-CONNECTOR-R009, CONN-TRINO-CONNECTOR-R012, CONN-TRINO-CONNECTOR-R014 — TRINO_CONNECTOR_* server-side settings only; the authentication mode is a server-side setting; no tool parameter carries configuration secrets.
- docs: CONN-TRINO-CONNECTOR-R004, CONN-TRINO-CONNECTOR-R011 — packaged prompts and skills plus the README boundary section.
- observability: CONN-TRINO-CONNECTOR-R007, CONN-TRINO-CONNECTOR-R010 — query status and lifecycle plus the cluster census.
- security-privacy: CONN-TRINO-CONNECTOR-R008, CONN-TRINO-CONNECTOR-R009, CONN-TRINO-CONNECTOR-R012, CONN-TRINO-CONNECTOR-R014, CONN-TRINO-CONNECTOR-R020, CONN-TRINO-CONNECTOR-R021 — the classifier, the write gate, the credential boundary, the mode dispatch, the transport certificate, and per-caller delegation.
- performance: CONN-TRINO-CONNECTOR-R002, CONN-TRINO-CONNECTOR-R007 — the bounded transport plus the row and deadline envelope.
- deploy: n/a: the serving platform deploys the package; this repository holds no deployment manifest.
- non-goals: n/a: non-goals are stated in spec.md; no row owns them.

## Contradictions

- same-repo: none found — the README boundary statement matches row CONN-TRINO-CONNECTOR-R011 and no tool name is duplicated.
- cross-repo-index: none found — row prefixes are disjoint between this repository and the generic SQL connector; no row ID is shared.
- constitution: none found — every repository article passes in the plan.md Constitution Check.
- ecosystem-boundaries: none found — Trino-specific surface is routed to the connector repository; reusable runtime stays in the SDK; no requirement is owned twice.

## Alternatives

- Official trino Python client. Rejected: it brings an unbounded transport and its own auth handling, bypassing the SDK bounded-client contract (CONN-TRINO-CONNECTOR-R002).
- Route Trino through the fleet's generic SQL connector. Rejected: the generic surface cannot own the Trino statement lifecycle or the cluster census; the boundary is recorded as CONN-TRINO-CONNECTOR-R011.
- Per-call write-enable argument. Rejected: it exposes the switch to callers; the server-side switch keeps authority server-side (CONN-TRINO-CONNECTOR-R009).
- Committed central runtime files (docker, compose, sanitizer, ignore lists). Rejected: they duplicate SDK-owned runtime; the package removed them.
- Client-side-only statement classification. Rejected: a client-only guard is bypassable; classification runs server-side before any submit path (CONN-TRINO-CONNECTOR-R008).
- Native Kerberos support inside the connector. Rejected: it adds native GSSAPI dependencies the SDK does not own; the mode refuses with a named code until the SDK provides a helper (CONN-TRINO-CONNECTOR-R019).
- Keeping the old distribution and package names as shims. Rejected: nothing is released yet; a hard cutover keeps one name across the distribution, package, settings, and spec IDs.

## Review

- Author: automated connector build (trino-connector).
- Reviewer: pending.
- No review items are open; the independent review has not run yet.
