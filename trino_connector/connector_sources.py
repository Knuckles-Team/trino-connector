"""Data sources of this connector, declared by tool name.

Served live as ``connector://resources``. Regenerate by editing the
declarations, not the tools. The catalog inventory is the one parameterless
read stream: every other browse tool needs a catalog/schema/table argument
that only a caller can supply.
"""

# ruff: noqa: E501
from __future__ import annotations

from scion_sdk.ingest.live_declaration import source_meta

CONNECTOR = "trino-connector"

SOURCES = (
    source_meta(
        tool="trino_list_catalogs",
        source_id="trino-catalogs",
        record_type="TrinoCatalog",
        id_field="name",
        preset={"doc_type": "trino_catalog", "params_style": "args"},
        records_path="catalogs",
        server="trino-connector",
        text_field="name",
        title_field="name",
        description="Every catalog this Trino coordinator serves (system.metadata.catalogs).",
    ),
)

SCHEMA_MAPPINGS = {
    "TrinoCatalog": {
        "fields": {},
        "ontology_class": "DataCatalog",
    },
}

RESOURCES = (
    {
        "id_prefix": "trinocatalog",
        "label": "Trino Catalog",
        "name": "TrinoCatalog",
    },
)
