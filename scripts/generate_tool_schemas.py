#!/usr/bin/env python3
"""Generate or check live MCP contracts without calling provider tools.

Run from the project environment: python scripts/generate_tool_schemas.py [--check].
All tools retain both schemas in schemas/mcp_tools.json. Only tools in real
extraction presets receive connector pins; an empty starter preset is valid.

The scaffold originally targeted ``scion_sdk.manifest.loader`` helpers that no
released SDK ever shipped. This script uses the shipped certification surface
instead: ``validate_live_tool_contract`` plus the canonical schema builders,
and it validates the packaged connector content the way the SDK does — through
``build_server``/``ConnectorContent`` — plus the packaged-file inventory.
"""

# spec: CONN-TRINO-CONNECTOR-R004

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

try:
    from fastmcp import Client
    from scion_sdk.connector import build_server
    from scion_sdk.manifest.live_contract import validate_live_tool_contract
    from scion_sdk.manifest.presets import ToolPreset
    from scion_sdk.manifest.tool_schema import (
        COMPATIBILITY_FINGERPRINT_ALGORITHM,
        canonical_input_schema,
        canonical_output_schema,
    )
except ImportError as exc:
    raise SystemExit(
        "Install this project's declared dependencies before generating schemas"
    ) from exc

PACKAGE = ROOT / "trino_connector"

#: Packaged content the connector manifest and the SDK content contract govern.
_PACKAGED_CONTENT = (
    "connector_manifest.yml",
    "skills",
    "prompts",
    "ontology",
    "connectors",
)


def _write_or_check(path: Path, value: dict, check: bool) -> None:
    text = (
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    )
    if check:
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            raise SystemExit(f"Stale generated contract: {path.relative_to(ROOT)}")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def _load_presets() -> dict[str, ToolPreset]:
    """The declared extraction presets, validated against the SDK model."""
    raw = json.loads((PACKAGE / "connectors/mcp_source_presets.json").read_text())
    return {
        name: ToolPreset.from_mapping(name, dict(value)) for name, value in raw.items()
    }


def _require_packaged_content() -> None:
    """Every packaged content surface exists (structure validation).

    Content *validity* (skills, prompts, ontology, manifest) is enforced by
    ``ConnectorContent`` inside ``build_server``; this inventory check keeps a
    deleted or renamed content directory from silently shipping.
    """
    missing = [name for name in _PACKAGED_CONTENT if not (PACKAGE / name).exists()]
    if missing:
        raise SystemExit(f"Connector package is missing content: {missing}")


async def generate(check: bool) -> None:
    _require_packaged_content()
    _, server = build_server("trino_connector", command_args=["--transport", "stdio"])
    async with Client(server) as client:
        tools = await client.list_tools()
    contracts = {}
    for tool in tools:
        contract = validate_live_tool_contract(tools, tool_name=tool.name)
        contracts[tool.name] = {
            "inputSchema": canonical_input_schema(tool),
            "outputSchema": canonical_output_schema(tool),
            "compatibility_sha256": contract.compatibility_sha256,
        }
    presets = _load_presets()
    pinned = {
        preset.tool: contracts[preset.tool]["compatibility_sha256"]
        for preset in presets.values()
        if preset.tool in contracts
    }
    _write_or_check(
        ROOT / "schemas/mcp_tools.json",
        {
            "algorithm": COMPATIBILITY_FINGERPRINT_ALGORITHM,
            "tools": contracts,
        },
        check,
    )
    _write_or_check(
        PACKAGE / "connectors/tool_schema_fingerprints.json",
        {
            "connector": "trino-connector",
            "algorithm": COMPATIBILITY_FINGERPRINT_ALGORITHM,
            "tools": pinned,
        },
        check,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    asyncio.run(generate(parser.parse_args().check))
