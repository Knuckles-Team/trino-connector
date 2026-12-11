# Trino Connector

![GitHub Repo stars](https://img.shields.io/github/stars/Knuckles-Team/trino-connector)
![GitHub forks](https://img.shields.io/github/forks/Knuckles-Team/trino-connector)
![GitHub contributors](https://img.shields.io/github/contributors/Knuckles-Team/trino-connector)
![GitHub license](https://img.shields.io/github/license/Knuckles-Team/trino-connector)
![GitHub last commit (by committer)](https://img.shields.io/github/last-commit/Knuckles-Team/trino-connector)
![GitHub pull requests](https://img.shields.io/github/issues-pr/Knuckles-Team/trino-connector)
![GitHub closed pull requests](https://img.shields.io/github/issues-pr-closed/Knuckles-Team/trino-connector)
![GitHub issues](https://img.shields.io/github/issues/Knuckles-Team/trino-connector)
![GitHub top language](https://img.shields.io/github/languages/top/Knuckles-Team/trino-connector)
![GitHub language count](https://img.shields.io/github/languages/count/Knuckles-Team/trino-connector)
![GitHub repo size](https://img.shields.io/github/repo-size/Knuckles-Team/trino-connector)
![GitHub repo file count (file type)](https://img.shields.io/github/directory-file-count/Knuckles-Team/trino-connector)
![PyPI - Version](https://img.shields.io/pypi/v/trino-connector)
![PyPI - Downloads](https://img.shields.io/pypi/dd/trino-connector)
![PyPI - License](https://img.shields.io/pypi/l/trino-connector)
![PyPI - Wheel](https://img.shields.io/pypi/wheel/trino-connector)
![PyPI - Implementation](https://img.shields.io/pypi/implementation/trino-connector)
![MCP Server](https://badge.mcpx.dev?type=server 'MCP Server')

Trino query-engine connector: catalog browse, distributed-query lifecycle, and
cluster information for Trino, exposed as typed MCP tools with a
statement-classifier write guard.

The [documentation site](https://knuckles-team.github.io/trino-connector/) contains the
full API, deployment, security, and operational reference. This README is the concise
entry point for installation and the supported runtime surfaces.

## Overview

`trino-connector` is a typed provider package for the agent ecosystem. It wraps the
Trino HTTP statement API (`/v1/statement`) as one typed tool per operation and
serves them through a governed MCP entry point. Configuration uses runtime
credential references; resolved credentials and private endpoints are never
committed.

## Key capabilities

- **Typed tool surface** — every operation is one tool with explicit, typed
  parameters; results and failures are bounded, sanitized dictionaries.
- **Statement-classifier write guard** — every statement is classified READ /
  WRITE / DDL / ADMIN before submission; writes and DDL require both an
  explicit `confirm=true` and the server-side `TRINO_CONNECTOR_ALLOW_WRITES`
  switch (default off).
- **One package, shared policy** — authentication, telemetry, and error
  handling follow the `scion-sdk` connector contracts.
- **Graph-ready content** — skills, prompts, ontology, and connector presets
  are packaged as discoverable data for the epistemic graph.
- **Operational safety** — TLS profiles, bounded responses, row/timeout caps,
  origin pinning on every pagination hop, and immutable container references
  are part of the deployment contract.

## Boundary with sql-mcp

`sql-mcp` remains the fleet's dialect-generic SQL connector. `trino-connector` owns
the Trino-specific surface only: Trino catalog/schema/table browse, the
distributed-query lifecycle (Trino query ids, cursor pagination,
`system.runtime` state), and cluster/node information. The two packages do
not import or wrap each other; the boundary is a specification row
(`CONN-TRINO-CONNECTOR-R011`) verified by `tests/test_sql_mcp_boundary.py`.

## Quick start

Install the package and run its generated entry points:

```bash
python -m pip install "trino-connector[mcp]"
trino-connector
```

For an on-demand run, use `uvx`:

```bash
uvx --from "trino-connector[mcp]" trino-connector
```

The networked server binds to loopback by default:

```bash
trino-connector --transport streamable-http --host 127.0.0.1 --port 8000
```

## Architecture

The provider keeps the boundary between transport and domain code explicit:

```text
client → MCP entry point → typed tool module → API client → provider
                                  └── skills, prompts, ontology, connector presets
```

The MCP surface is one typed tool per operation — no action router, no JSON
blob parameters. Regenerate `schemas/mcp_tools.json` with
`python scripts/generate_tool_schemas.py` after changing a tool contract, and
keep the examples below aligned with that schema.

<!-- MCP-TOOLS-TABLE:START -->

| Tool | Purpose |
|---|---|
| `trino_list_catalogs` | List every catalog the coordinator serves |
| `trino_list_schemas` | List the schemas inside one catalog |
| `trino_list_tables` | List the tables and views of one schema |
| `trino_describe_table` | Describe one table's columns |
| `trino_show_stats` | Show the column statistics Trino holds for one table |
| `trino_run_query` | Run one READ statement with a bounded rows/timeout envelope |
| `trino_query_status` | Report one query's runtime state and timings |
| `trino_cancel_query` | Cancel one running query (confirm-gated) |
| `trino_run_statement` | Submit one gated WRITE/DDL statement (confirm + server switch) |
| `trino_server_info` | Report the coordinator's server identity |
| `trino_list_nodes` | List the cluster's nodes |
| `trino_cluster_summary` | Summarize server identity, nodes, and query-state census |

<!-- MCP-TOOLS-TABLE:END -->

## Authentication modes

`TRINO_CONNECTOR_AUTH_MODE` selects the outbound credential scheme; it
defaults to `none`. The Trino access identity (setting `TRINO_CONNECTOR_USER`,
header `X-Trino-User`) is optional in `none` mode and required in every other
mode; no credential is ever taken as a tool parameter. Misconfiguration
refuses with one named code (`auth_mode_unknown`, `auth_config_incomplete`,
`auth_mode_not_implemented`); a refusal never carries a resolved secret.

| Mode | Settings | Outbound headers |
|---|---|---|
| `none` (default) | optional `TRINO_CONNECTOR_USER` | none (the identity header goes out only when `TRINO_CONNECTOR_USER` is set) |
| `basic` | `TRINO_CONNECTOR_BASIC_USER_REF`, `TRINO_CONNECTOR_BASIC_PASSWORD_REF` | `Authorization: Basic …` |
| `jwt` | `TRINO_CONNECTOR_JWT_REF` | `Authorization: Bearer …` |
| `oauth2` | exactly one of `TRINO_CONNECTOR_OAUTH2_TOKEN_URL` / `TRINO_CONNECTOR_OAUTH2_ISSUER`, plus `TRINO_CONNECTOR_OAUTH2_CLIENT_ID`, `TRINO_CONNECTOR_OAUTH2_CLIENT_SECRET_REF`; optional `TRINO_CONNECTOR_OAUTH2_AUDIENCE`, `TRINO_CONNECTOR_OAUTH2_SCOPE` | `Authorization: Bearer …` from the client-credentials grant |
| `kerberos` | `TRINO_CONNECTOR_KERBEROS_PRINCIPAL`, exactly one of `TRINO_CONNECTOR_KERBEROS_KEYTAB_REF` / `TRINO_CONNECTOR_KERBEROS_CACHE`; optional `TRINO_CONNECTOR_KERBEROS_SERVICE` (default `HTTP`), `TRINO_CONNECTOR_KERBEROS_HOST` | `Authorization: Negotiate …` (SPNEGO, via the SDK Kerberos helper; requires a scion-sdk release carrying `scion_sdk.auth.kerberos` — a release without it refuses with `auth_mode_not_implemented`) |
| `certificate` | the SDK TLS profile for the `trino` service (`TRINO_CLIENT_CERT`, `TRINO_CLIENT_KEY`, or their `_REF` forms) | none (the transport authenticates) |

Per-caller delegation keeps precedence over the static mode: with
`ENABLE_DELEGATION=true` the SDK `DelegatedTokenAuth` resolves the verified
caller per request, whatever `TRINO_CONNECTOR_AUTH_MODE` says.

## MCP configuration

The server supports local `stdio` and authenticated `streamable-http` deployments.
Keep endpoint, credential, selector, and TLS references in SDK configuration; do not put
resolved values in client configuration.

```json
{
  "mcpServers": {
    "trino-connector": {
      "command": "trino-connector",
      "args": [],
      "env": {
        "TRINO_CONNECTOR_BASE_URL": "https://trino.example.invalid",
        "TRINO_CONNECTOR_USER": "service-account",
        "TRINO_CONNECTOR_AUTH_MODE": "jwt",
        "TRINO_CONNECTOR_JWT_REF": "<env://TRINO_CONNECTOR_JWT_TOKEN>",
        "TRINO_CONNECTOR_ALLOW_WRITES": "false"
      }
    }
  }
}
```

For a networked deployment, use an authenticated TLS ingress and keep the allowlist in
`MCP_ALLOWED_HOSTS`. A configured remote example is `https://service.example.invalid/mcp`;
it is documentation-only and is never contacted by the generator.

<!-- MCP-CONFIG-EXAMPLES:START -->

```json
{
  "mcpServers": {
    "trino-connector": {
      "command": "trino-connector",
      "args": ["--transport", "streamable-http", "--port", "8000"],
      "env": {
        "TRANSPORT": "streamable-http",
        "HOST": "127.0.0.1",
        "PORT": "8000",
        "TRINO_CONNECTOR_BASE_URL": "https://trino.example.invalid",
        "TRINO_CONNECTOR_USER": "service-account",
        "TRINO_CONNECTOR_AUTH_MODE": "none",
        "TRINO_CONNECTOR_ALLOW_WRITES": "false"
      }
    }
  }
}
```

<!-- MCP-CONFIG-EXAMPLES:END -->

Container builds install this checkout, so the connector need not be published first.
The container files are rendered at build time by the shared `connector-render`
command (`pipelines-connector render`); they are never committed. Build from the
rendered tree:

```bash
docker build --target mcp -t example/trino-connector:mcp docker/
```

Deploy reviewed images by digest (`trino-connector@sha256:<digest>`) and include
`--cap-drop=ALL` in the runtime policy. The [deployment guide](https://knuckles-team.github.io/trino-connector/deployment/)
contains the complete transport and container examples.

## Documentation

Use the [Pages documentation](https://knuckles-team.github.io/trino-connector/) for
installation details, API capabilities, deployment profiles, platform integration,
and the concept registry. The concise local references remain available at:

- [Installation](docs/installation.md)
- [Usage](docs/usage.md)
- [Deployment](docs/deployment.md)
- [Platform](docs/platform.md)
- [Concept registry](docs/concepts.md)

## Development

Create an isolated branch, install the test extra, and run the complete local gate:

```bash
uv sync --extra test
pytest tests -q
pre-commit run --all-files
```

Keep MCP examples and environment documentation aligned with the implemented settings.
Add focused positive and adversarial tests for every behavior change. See
`AGENTS.md` for the current module ownership and release checks.

## License

This project is distributed under the MIT license. See [LICENSE](LICENSE) for the
complete terms.
