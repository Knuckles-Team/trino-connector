# trino-connector specifications

These specs follow the ecosystem [spec standard](https://github.com/Knuckles-Team/pipelines/blob/main/reference/spec-standard.md): one owning spec per capability, extend an existing spec before creating one, audits and reviews land in the owning spec, one ID and title form, one file set. The `spec-standard` gate enforces it.

## Owner

This repository owns the specs with the ID prefix `CONN-TRINO-CONNECTOR`. The connector contract, certification, and transport rules belong to [scion-sdk](https://github.com/Knuckles-Team/scion-sdk/tree/main/specs). The spec-delivery page rules belong to [pipelines](https://github.com/Knuckles-Team/pipelines/tree/main/specs). The generic dialect-generic SQL surface belongs to the `sql-mcp` repository (`CONN-SQL-MCP-`); this package owns only the Trino-specific surface (row `CONN-TRINO-CONNECTOR-R011`).

## Add a spec

Read the existing specs first. Extend the spec that owns the behavior. Create a spec only for a capability that no spec owns. Start from the templates of the spec standard in `specs/<area>/`, set the ID to `CONN-TRINO-CONNECTOR` or `CONN-TRINO-CONNECTOR-<AREA>`, and add one index line below.

## Local specifications

- [`CONN-TRINO-CONNECTOR`](trino-connector/spec.md) — Trino catalog browse, distributed-query lifecycle, statement-guard write gate, and cluster information.
