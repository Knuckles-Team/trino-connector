# CONN-TRINO-CONNECTOR — Data model

Governing specification: [spec.md](spec.md). The package persists nothing; these are
the shapes that cross the wire and the lifecycle the read path drives.

## Entities

- TrinoCatalog, TrinoSchema, TrinoTable, TrinoColumn — browse rows mapped from the
  metadata catalogs, `information_schema`, and `SHOW` (CONN-TRINO-CONNECTOR-R006).
- QueryHandle — the cursor and query id returned at submission (CONN-TRINO-CONNECTOR-R007).
- QueryStatus — state, progress, and queued time from `system.runtime.queries`
  (CONN-TRINO-CONNECTOR-R007).
- ServerInfo, ClusterNode, ClusterSummary — server identity, node census, and the
  composed summary (CONN-TRINO-CONNECTOR-R010).
- StatementClass — the READ, WRITE, DDL, ADMIN enum owned by the classifier
  (CONN-TRINO-CONNECTOR-R008).

## State machine: trino-query

The read-query lifecycle owned by the read path (CONN-TRINO-CONNECTOR-R007). A statement
that fails the read gate never enters this machine.

| From | Event | To |
|---|---|---|
| submitted | engine accepts the cursor | running |
| submitted | in-band error or non-2xx HTTP at submit | failed |
| running | next page of rows available | running |
| running | row cap reached | truncated |
| running | deadline exceeded | canceled |
| running | engine state FINISHED | finished |
| running | engine state FAILED | failed |
| running | operator cancel with confirm=true | canceled |

- Initial: submitted — the statement passed the read gate and was accepted at the wire.
- Terminal: finished, truncated, canceled, failed — no event leaves a terminal state.
- Refusal: a non-READ statement is refused at the gate and never enters the machine; status or cancel of an unknown or already-terminal query id is refused as not-found.
- Illegal pairs: submitted to finished without an accepted cursor; running to submitted; any transition out of a terminal state.
