# trino-connector constitution

This repository inherits the [organization constitution](https://github.com/Knuckles-Team/pipelines/blob/main/.specify/memory/constitution.md) version 1.14.0. Every article of that constitution applies here. This file stays to one page. `.specify/templates/` is vended by pipelines; do not edit it.

**Inherits**: organization constitution v1.14.0 | **Version**: 1.0.0 | **Ratified**: 2026-12-08 | **Last amended**: 2026-12-08

## Organization standards

- [Spec standard](https://github.com/Knuckles-Team/pipelines/blob/main/reference/spec-standard.md): one owning spec per capability, computed states, `Spec:` trailers.
- [Ecosystem boundaries](https://github.com/Knuckles-Team/pipelines/blob/main/reference/ecosystem-boundaries.md): which repository owns which requirement.
- [Wording standard](https://github.com/Knuckles-Team/pipelines/blob/main/reference/ste.md): sentences of 20 words or fewer, with `must`, `should`, or `may`.

## Repository articles

### R-I. Writes fail closed

A statement reaches the wire only with an explicit per-call confirm and the enabled
server-side write switch. Classification ambiguity is a refusal, never a guess.

**Enforced by:** row CONN-TRINO-CONNECTOR-R009, the classifier row CONN-TRINO-CONNECTOR-R008, and `tests/test_write_gate.py`.

**Plan check:** Does the plan keep the write switch server-side, default off, with no per-call override?

### R-II. Credentials stay server-side

No tool parameter carries a credential, token, or caller identity. Resolution happens
only from server-side settings at client construction.

**Enforced by:** row CONN-TRINO-CONNECTOR-R012 and `tests/test_credential_boundary.py`.

**Plan check:** Does every credential resolve from server-side configuration only?

### R-III. Transport is bounded and errors are sanitized

Every request and response carries origin, TLS, redirect, deadline, and response-size
limits. Upstream error details are bounded and stripped of stack text.

**Enforced by:** row CONN-TRINO-CONNECTOR-R002 and `tests/test_api_wrapper.py`.

**Plan check:** Does every request leave through the bounded base client with the limits enforced?

## Repository limits

| Limit | Value | Source |
|---|---|---|
| Write switch default | off | `trino_connector/auth.py` |
| Response bounds | size cap and deadline | `trino_connector/api/api_client_base.py` |
| Query envelope | row cap and deadline | `trino_connector/mcp/mcp_trino.py` |

Amend this file in a reviewed change. State the impact in the pull request. When the organization constitution changes its version, update the **Inherits** line in the same change.
