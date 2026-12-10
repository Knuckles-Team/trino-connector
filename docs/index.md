# trino-connector

Trino **query-engine connector** built on the connector SDK — a typed,
one-tool-per-operation MCP connector with a statement-classifier write guard.

!!! info "Official documentation"
    This site is the canonical reference for `trino-connector`, maintained alongside
    every release.

[![PyPI](https://img.shields.io/pypi/v/trino-connector)](https://pypi.org/project/trino-connector/)
![MCP Server](https://badge.mcpx.dev?type=server 'MCP Server')
[![License](https://img.shields.io/pypi/l/trino-connector)](https://github.com/Knuckles-Team/trino-connector/blob/main/LICENSE)
[![GitHub](https://img.shields.io/badge/source-GitHub-181717?logo=github)](https://github.com/Knuckles-Team/trino-connector)

## Overview

`trino-connector` wraps the Trino HTTP statement API with typed, deterministic MCP
tools: catalog browse, bounded read-only queries with cursor lifecycle,
confirm-gated WRITE/DDL submission, and cluster information.

Tools resolve `TRINO_CONNECTOR_BASE_URL`, `TRINO_CONNECTOR_USER`,
`TRINO_CONNECTOR_AUTH_MODE` (with its mode settings), and the SDK TLS profile when invoked.
Discovery requires no vendor credentials or live service.

## Explore the documentation

<div class="grid cards" markdown>

- :material-rocket-launch: **[Installation](installation.md)** — pip, source, extras, and the prebuilt Docker image.
- :material-server-network: **[Deployment](deployment.md)** — run local transports or connect through an authenticated TLS ingress.
- :material-console: **[Usage](usage.md)** — the MCP tools, the Python client, and the CLI.
- :material-database-cog: **[Backing Platform](platform.md)** — deploy the target service with Docker.
- :material-sitemap: **[Overview](overview.md)** — the typed tool surface and architecture.
- :material-graph: **[Concepts](concepts.md)** — the CONCEPT ID registry.

</div>
