---
name: trino-starter
description: >-
  Use when working with Trino through this package's MCP server — browsing
  catalogs, running read-only queries with bounded envelopes, checking or
  cancelling query lifecycle, or submitting gated writes. Covers the
  statement-classifier guard and the confirm/switch write policy.
license: MIT
tags: [trino, mcp, query-engine, catalog, sql]
metadata:
  version: '0.2.0'
---

# Trino Starter Skill

Use this package's MCP server to work with a Trino query engine. Every tool
is typed; nothing accepts a credential or a caller identity — the Trino
access identity and any token resolve server-side from `TRINO_CONNECTOR_*`
settings.

## Capabilities

1. **Browse** — `trino_list_catalogs`, `trino_list_schemas`,
   `trino_list_tables`, `trino_describe_table`, `trino_show_stats`.
   Arguments are plain Trino identifiers; anything else is rejected before
   any request.
2. **Read** — `trino_run_query` runs one READ statement (SELECT/WITH/SHOW/
   DESCRIBE/EXPLAIN/VALUES) with a server-capped rows/timeout envelope.
   The envelope reports `truncated`, `timed_out`, and the `query_id`.
3. **Lifecycle** — `trino_query_status` reports one query's state and
   timings; `trino_cancel_query` (confirm=true) cancels a running query.
4. **Gated writes** — `trino_run_statement` submits WRITE/DDL only with
   `confirm=true` AND the operator-enabled `TRINO_CONNECTOR_ALLOW_WRITES` switch.
   The statement classifier rejects multi-statement payloads and fails
   closed on anything unclassifiable. ADMIN statements are never
   submittable.
5. **Cluster** — `trino_server_info`, `trino_list_nodes`,
   `trino_cluster_summary` for coordinator identity, node census, and
   query-state counts.

## Workflow

1. Browse to discover catalogs, schemas, and tables.
2. Run a bounded read query; inspect `truncated`/`timed_out` before
   concluding a result is complete.
3. For long-running queries, check `trino_query_status`; cancel with
   `trino_cancel_query` when needed.
4. Never attempt a write through `trino_run_query`; route it through
   `trino_run_statement` and expect the gate to require operator enablement.
