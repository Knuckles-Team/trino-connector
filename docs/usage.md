# Usage — API / CLI / MCP

`trino-connector` exposes the same capability three ways: as **MCP tools** an agent
calls, as a **Python API** you import, and as a **CLI**.

## As an MCP server

Once [deployed](deployment.md), the server registers the consolidated Trino
tool module (`trino_connector/mcp/mcp_trino.py`, registrar `register_trino_tools`).
The module is togglable with the `TRINO_TOOLTOOL` environment flag and
defaults to registered.

## As a Python API

```python
from trino_connector.auth import get_client

api = get_client()                       # resolves SDK settings and credential references
catalogs = api.list_catalogs()           # read-only browse
result = api.run_query("SELECT 1")        # bounded READ envelope (rows + deadline)
```

WRITE and DDL never go through `run_query`; they are submitted only behind the
confirm-gated, switch-gated write path enforced at the tool layer.

## As a CLI

Configure `TRINO_CONNECTOR_BASE_URL`, `TRINO_CONNECTOR_USER` (the Trino access identity;
optional in `none` mode, required by every other mode),
`TRINO_CONNECTOR_AUTH_MODE` (the outbound authentication scheme; `none` by default), and
one SDK TLS profile selector through operator-provided settings, then run
`trino-connector --transport stdio`.

### Explicit HTTP endpoint

HTTPS remains the default. For an existing HTTP-only endpoint you are authorized
to use, set `TRINO_CONNECTOR_BASE_URL=http://service.example.invalid` and explicitly
set `TRINO_CONNECTOR_ALLOW_PLAINTEXT=true`. This forwards the SDK's
`HttpClientOptions.allow_plaintext` choice only to that vendor client. Requests
remain bound to its exact scheme, host and port; redirects stay disabled.
HTTP carries requests without TLS encryption. The flag never retries HTTPS over
HTTP, changes certificate verification, or authorizes another endpoint. OIDC
token exchanges retain their separate TLS policy. Leave the flag false for HTTPS.
