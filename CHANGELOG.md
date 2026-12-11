# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

Scaffold generated: 2026-12-07. This is not a release or delivery date.

### Added
- Initial scaffold; release and delivery remain unclaimed.
- Modular subfolders for API wrappers (`api/`) and action-routed MCP tools (`mcp/`).
- Material-theme mkdocs documentation site (7 standard pages).
- Full pre-commit quality gate and flat `tests/` structure.
- Outbound authentication modes through `TRINO_CONNECTOR_AUTH_MODE` (default
  `none`: no `Authorization` header and an optional identity header); `basic`,
  `jwt`, `oauth2` client-credentials, `kerberos` SPNEGO Negotiate through the
  SDK Kerberos helper (activated by the scion-sdk release that carries
  `scion_sdk.auth.kerberos`; a release without it refuses with a named code),
  and `certificate` modes. Per-caller delegation keeps precedence.
  Rows `CONN-TRINO-CONNECTOR-R014` through `CONN-TRINO-CONNECTOR-R021`.

### Changed
- Hard-cutover rename: distribution `trino-connector`, Python package
  `trino_connector`, console script `trino-connector`, server-side settings
  `TRINO_CONNECTOR_*`, and spec prefix `CONN-TRINO-CONNECTOR-`. No alias or shim
  carries the previous name; the GitHub repository rename happens at landing.
