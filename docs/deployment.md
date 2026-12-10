# Deployment

This page covers running `trino-connector` as long-lived servers.

## Build from a reviewed source commit

The production Dockerfile installs the local package and its selected runtime
extra from the repository root. It does not download `trino-connector` from an
index. The build copies the complete `trino_connector/` directory, including generated
tool schema contracts, prompts, skills, ontology and connector data. Runtime images
contain the installed package; source tooling remains outside the final stage.

Use an exact reviewed commit as the build context. The Dockerfile is rendered at
build time by the shared `connector-render` command and is never committed; for a
local build, render it into `docker/` first, then build from the rendered tree:

```bash
SOURCE_COMMIT=$(git rev-parse --verify 'HEAD^{commit}')
pipelines-connector render --out docker/
docker build \
  --target mcp \
  --label "org.opencontainers.image.revision=$SOURCE_COMMIT" \
  --tag trino-connector:mcp-local docker/
```

The shared
[container workflow](https://github.com/Knuckles-Team/pipelines/blob/7b3d18d72b5622d455ece3bbe45a9482bc6e8b5e/.github/workflows/container_pipeline.yml)
also checks out the exact workflow commit. Build only on an approved image-build
host. Publish through the repository's approved process, then deploy the returned
image manifest digest through `MCP_IMAGE` (and `AGENT_IMAGE` when enabled).
A source commit does not freeze the index-resolved dependency closure. For a
qualified offline wheel build, use the shared
[runtime artifact contract](https://github.com/Knuckles-Team/pipelines/blob/7b3d18d72b5622d455ece3bbe45a9482bc6e8b5e/reference/container-runtime.md)
with its producer receipts and full hashes. This scaffold does not claim that
qualification or provision a producer, registry credentials or deployment.

> `trino-connector` ships an **MCP server** (console script `trino-connector`).

<!-- BEGIN GENERATED: deployment-options -->
## Deployment Options

`trino-connector` exposes its MCP server (console script `trino-connector`) four ways. Pick the
row that matches where the server runs relative to your MCP client, then copy the
matching `mcp_config.json` below.

| # | Option | Transport | Where it runs | `mcp_config.json` key |
|---|--------|-----------|---------------|------------------------|
| 1 | stdio | `stdio` | client launches a subprocess | `command` |
| 2 | Streamable-HTTP (local) | `streamable-http` | a local network port | `command` or `url` |
| 3 | Local container | `stdio` | reviewed Docker / Podman image on this host | `command` |
| 4 | Remote URL | `streamable-http` | operator-owned authenticated TLS ingress | `url` |

### 1. stdio (local subprocess)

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

### 2. Streamable-HTTP (local process)

```bash
trino-connector --transport streamable-http --host 127.0.0.1 --port 8000
curl -s http://loopback.invalid:8000/health        # {"status":"OK"}
```

Connect to the running process by URL:

```json
{
  "mcpServers": {
    "trino-connector": { "url": "http://loopback.invalid:8000/mcp" }
  }
}
```

### 3. Local container

Launch a container directly from `mcp_config.json` (swap `docker` for `podman` for a
daemonless runtime):

```json
{
  "mcpServers": {
    "trino-connector": {
      "command": "docker",
      "args": [
        "run", "-i", "--rm", "--read-only", "--cap-drop=ALL",
        "--security-opt=no-new-privileges", "--pids-limit=256",
        "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=64m",
        "-e", "TRANSPORT=stdio",
        "<registry>/trino-connector@sha256:<digest>"
      ]
    }
  }
}
```

Supply the provider profile through the operator-owned connector configuration mount or secret
projection. The image and this document contain no endpoint, credential, or trust material.

### 4. Remote URL (authenticated TLS ingress)

When the server is deployed remotely, connect through its operator-supplied
authenticated HTTPS ingress; no local process or image is required:

```json
{
  "mcpServers": {
    "trino-connector": { "url": "https://service.example.invalid/mcp" }
  }
}
```

Configure outbound MCP identity and trust references in SDK configuration. The server
must use direct TLS or an explicitly trusted TLS-terminating ingress and an exact
`MCP_ALLOWED_HOSTS` policy; do not commit the endpoint, credentials, or trust paths.
<!-- END GENERATED: deployment-options -->

## Docker Compose

The compose file is rendered at build time by the shared `connector-render`
command and is never committed; render it first, then bring the stack up:

```bash
pipelines-connector render --out docker/
docker compose -f docker/mcp.compose.yml up -d      # MCP server only
```
