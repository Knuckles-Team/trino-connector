# Concept Registry — trino-connector

> **Prefix**: `CONCEPT:TRINO-*`
> **Version**: 0.2.0
> **Bridge**: [`CONCEPT:ECO-4.0`](https://github.com/Knuckles-Team/agent-utilities/blob/main/docs/concepts.md) (Unified Toolkit Ingestion)

---

## Project-Specific Concepts

| Concept ID | Name | Description |
|------------|------|-------------|
| `CONCEPT:TRINO-001` | Statement Guard and Write Gate | Every submitted statement is classified READ / WRITE / DDL / ADMIN and fails closed; writes and DDL require both `confirm=true` and the server-side `TRINO_CONNECTOR_ALLOW_WRITES` switch (default off) |
| `CONCEPT:TRINO-002` | Catalog Browse | Read-only catalog/schema/table browsing over `system.metadata.catalogs`, `SHOW SCHEMAS`, and `information_schema`; Trino-specific surface separated from the generic `sql-mcp` connector |
| `CONCEPT:TRINO-003` | Query Lifecycle | Distributed-query lifecycle on the `/v1/statement` protocol: bounded read submission, cursor polling, status from `system.runtime.queries`, and confirm-gated `system.runtime.kill_query` cancellation |
| `CONCEPT:TRINO-004` | Cluster Information | Coordinator identity (`/v1/info`), node census (`system.runtime.nodes`), and query-state summary; no dependence on the unauthenticated `/v1/node` or `/v1/cluster` endpoints |
| `CONCEPT:TRINO-005` | Credential Boundary | The Trino access identity, the outbound authentication-mode credentials, write switch, and row/timeout caps resolve server-side from `TRINO_CONNECTOR_*` settings only; no tool parameter carries a credential or identity |

## Cross-Project References (from agent-utilities)

| Concept ID | Name | Origin |
|------------|------|--------|
| `CONCEPT:ECO-4.0` | Unified Toolkit Ingestion | agent-utilities |
| `CONCEPT:ORCH-1.2` | Confidence-Gated Router | agent-utilities |
| `CONCEPT:OS-5.1` | Prompt Injection Defense | agent-utilities |
