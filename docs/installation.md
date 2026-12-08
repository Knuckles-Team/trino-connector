# Installation

`trino-mcp` is a standard Python package and a prebuilt container image.

## Requirements

- **Python 3.12–3.14**.
- SDK configuration containing the service origin, a credential reference and TLS profile selectors.

## From PyPI (recommended)

```bash
pip install trino-mcp
```

### Optional extras

| Extra | Install | Pulls in |
|---|---|---|
| `mcp` | `pip install "trino-mcp[mcp]"` | MCP runtime + SDK graph client |
| `all` | `pip install "trino-mcp[all]"` | Everything above |

## From source

```bash
git clone https://github.com/Knuckles-Team/trino-mcp.git
cd trino-mcp
pip install -e ".[mcp]"
```

## Docker

```bash
IMAGE_REF='<registry>/trino-mcp@sha256:<digest>'
docker pull "$IMAGE_REF"
```
