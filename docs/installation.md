# Installation

`trino-connector` is a standard Python package and a prebuilt container image.

## Requirements

- **Python 3.12–3.14**.
- SDK configuration containing the service origin, a credential reference and TLS profile selectors.

## From PyPI (recommended)

```bash
pip install trino-connector
```

### Optional extras

| Extra | Install | Pulls in |
|---|---|---|
| `mcp` | `pip install "trino-connector[mcp]"` | MCP runtime + SDK graph client |
| `all` | `pip install "trino-connector[all]"` | Everything above |

## From source

```bash
git clone https://github.com/Knuckles-Team/trino-connector.git
cd trino-connector
pip install -e ".[mcp]"
```

## Docker

```bash
IMAGE_REF='<registry>/trino-connector@sha256:<digest>'
docker pull "$IMAGE_REF"
```
