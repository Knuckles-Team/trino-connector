"""Resolve credential references only when constructing a vendor client.

The Trino access identity (``TRINO_CONNECTOR_USER``) and the optional bearer
reference (``TRINO_CONNECTOR_TOKEN_REF``) resolve server-side here; no MCP tool
parameter can carry a credential or a caller identity. The write switch
(``TRINO_CONNECTOR_ALLOW_WRITES``) is read by the tool layer at call time, never
exposed as a per-call override.
"""

from contextlib import ExitStack

from scion_sdk.auth.delegation import DelegatedTokenAuth, DelegationSettings
from scion_sdk.auth.static import bearer_auth
from scion_sdk.config import load_config, setting
from scion_sdk.http.client import build_http_client
from scion_sdk.http.options import HttpClientOptions
from scion_sdk.tls.resolve import resolve_tls_profile

from .api import ApiClientTrino

_client: ApiClientTrino | None = None
_resources = ExitStack()


def get_client() -> ApiClientTrino:
    """Build one client; delegated auth resolves the verified caller per request."""
    global _client, _resources
    if _client is not None:
        return _client
    load_config()
    base_url = setting("TRINO_CONNECTOR_BASE_URL", "")
    if not base_url:
        raise ValueError("TRINO_CONNECTOR_BASE_URL is required")
    trino_user = setting("TRINO_CONNECTOR_USER", "")
    if not str(trino_user or "").strip():
        raise ValueError("TRINO_CONNECTOR_USER is required (the Trino access identity)")
    with ExitStack() as resources:
        tls = resolve_tls_profile("trino")
        resources.callback(tls.cleanup)
        delegation = DelegationSettings.from_settings()
        if delegation.enabled:
            token_tls = resolve_tls_profile("oidc")
            resources.callback(token_tls.cleanup)
            token_client = build_http_client(
                HttpClientOptions(base_url=delegation.token_endpoint, tls=token_tls)
            )
            resources.callback(token_client.close)
            auth = DelegatedTokenAuth(delegation, http_client=token_client)
        else:
            auth = bearer_auth(setting("TRINO_CONNECTOR_TOKEN_REF", ""))
        client = ApiClientTrino(
            base_url=base_url,
            auth=auth,
            tls_profile=tls,
            allow_plaintext=setting("TRINO_CONNECTOR_ALLOW_PLAINTEXT", False),
            trino_user=str(trino_user),
        )
        resources.callback(client.close)
        _resources = resources.pop_all()
        _client = client
    return _client


def close_client() -> None:
    """Release the cached client and any materialized TLS resources."""
    global _client
    try:
        _resources.close()
    finally:
        _client = None
