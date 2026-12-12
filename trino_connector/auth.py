"""Resolve the configured authentication mode only when constructing a client.

The Trino access identity (``TRINO_CONNECTOR_USER``) resolves server-side
here; no MCP tool parameter can carry a credential or a caller identity.
The authentication mode (``TRINO_CONNECTOR_AUTH_MODE``) selects the outbound
credential scheme and defaults to ``none``: no Authorization header and an
optional Trino identity header. Per-caller delegation
(``ENABLE_DELEGATION``) keeps precedence over the static mode. The write
switch (``TRINO_CONNECTOR_ALLOW_WRITES``) is read by the tool layer at call
time, never exposed as a per-call override. Mode ``kerberos`` builds the
SDK Kerberos helper (SPNEGO Negotiate) from its settings when the installed
scion-sdk release carries it.

Every mode refuses a misconfiguration with one named code
(``auth_mode_unknown``, ``auth_config_incomplete``,
``auth_mode_not_implemented``) and a bounded message; resolved secrets never
enter an error message, a log record, or a repr.
"""

from collections.abc import Callable
from contextlib import ExitStack

import httpx
from scion_sdk.auth.delegation import DelegatedTokenAuth, DelegationSettings
from scion_sdk.auth.oidc import ClientCredentialsConfig, client_credentials_auth
from scion_sdk.auth.static import basic_auth, bearer_auth
from scion_sdk.auth.tokens import TokenRequestError
from scion_sdk.auth.values import resolved_credential
from scion_sdk.config import load_config, setting
from scion_sdk.exceptions import AuthError
from scion_sdk.http.client import build_http_client
from scion_sdk.http.options import HttpClientOptions
from scion_sdk.tls.profile import ResolvedTLSProfile
from scion_sdk.tls.resolve import resolve_tls_profile

from .api import ApiClientTrino

_client: ApiClientTrino | None = None
_resources = ExitStack()

#: The supported outbound authentication modes; ``none`` is the default.
AUTH_MODES = ("none", "basic", "jwt", "oauth2", "kerberos", "certificate")


class AuthModeError(ValueError):
    """A named, secret-free refusal of an unusable authentication configuration."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


def _setting(name: str) -> str:
    """One server-side setting as a stripped string; never a secret value."""
    value = setting(name, "")
    return str(value).strip() if isinstance(value, str) else ""


def _auth_mode() -> str:
    """The configured mode, defaulted to ``none``; an unknown value refuses."""
    mode = _setting("TRINO_CONNECTOR_AUTH_MODE").lower() or "none"
    if mode not in AUTH_MODES:
        raise AuthModeError(
            "auth_mode_unknown",
            "TRINO_CONNECTOR_AUTH_MODE must be one of: " + ", ".join(AUTH_MODES),
        )
    return mode


def _credential_error(setting_names: str) -> AuthModeError:
    """One bounded refusal for unresolvable credential references; no values."""
    return AuthModeError(
        "auth_config_incomplete",
        f"the credential references do not resolve; check {setting_names}",
    )


def _none_auth() -> httpx.Auth:
    """Mode ``none``: no Authorization header; the identity header only."""
    return httpx.Auth()


def _basic_auth() -> httpx.Auth:
    """Mode ``basic``: HTTP Basic from a user reference and a password reference."""
    user_ref = _setting("TRINO_CONNECTOR_BASIC_USER_REF")
    password_ref = _setting("TRINO_CONNECTOR_BASIC_PASSWORD_REF")
    if not user_ref or not password_ref:
        raise AuthModeError(
            "auth_config_incomplete",
            "basic mode needs TRINO_CONNECTOR_BASIC_USER_REF and "
            "TRINO_CONNECTOR_BASIC_PASSWORD_REF secret references",
        )
    try:
        user = resolved_credential(user_ref, None)
        return basic_auth(user, password_ref)
    except (ValueError, RuntimeError) as exc:
        # SecretReferenceError and the header validation are ValueErrors;
        # an unavailable credential is a RuntimeError. Never re-raise text.
        raise _credential_error(
            "TRINO_CONNECTOR_BASIC_USER_REF and TRINO_CONNECTOR_BASIC_PASSWORD_REF"
        ) from exc


def _jwt_auth() -> httpx.Auth:
    """Mode ``jwt``: a bearer token from one secret reference."""
    token_ref = _setting("TRINO_CONNECTOR_JWT_REF")
    if not token_ref:
        raise AuthModeError(
            "auth_config_incomplete",
            "jwt mode needs TRINO_CONNECTOR_JWT_REF, a secret reference "
            "to the bearer token",
        )
    try:
        return bearer_auth(token_ref)
    except (ValueError, RuntimeError) as exc:
        raise _credential_error("TRINO_CONNECTOR_JWT_REF") from exc


def _oauth2_auth(tls: ResolvedTLSProfile) -> httpx.Auth:
    """Mode ``oauth2``: the client-credentials grant through the SDK helper."""
    token_url = _setting("TRINO_CONNECTOR_OAUTH2_TOKEN_URL")
    issuer = _setting("TRINO_CONNECTOR_OAUTH2_ISSUER")
    client_id = _setting("TRINO_CONNECTOR_OAUTH2_CLIENT_ID")
    secret_ref = _setting("TRINO_CONNECTOR_OAUTH2_CLIENT_SECRET_REF")
    if bool(token_url) == bool(issuer):
        raise AuthModeError(
            "auth_config_incomplete",
            "oauth2 mode needs exactly one of TRINO_CONNECTOR_OAUTH2_TOKEN_URL "
            "or TRINO_CONNECTOR_OAUTH2_ISSUER",
        )
    missing = [
        name
        for name, value in (
            ("TRINO_CONNECTOR_OAUTH2_CLIENT_ID", client_id),
            ("TRINO_CONNECTOR_OAUTH2_CLIENT_SECRET_REF", secret_ref),
        )
        if not value
    ]
    if missing:
        raise AuthModeError(
            "auth_config_incomplete",
            "oauth2 mode needs " + ", ".join(missing),
        )
    try:
        config = ClientCredentialsConfig(
            issuer=issuer,
            token_url=token_url,
            client_id=client_id,
            client_secret_ref=secret_ref,
            audience=_setting("TRINO_CONNECTOR_OAUTH2_AUDIENCE"),
            scope=_setting("TRINO_CONNECTOR_OAUTH2_SCOPE"),
        )
        return client_credentials_auth(config, tls=tls)
    except (ValueError, RuntimeError, TokenRequestError) as exc:
        # Invalid settings are ValueErrors (pydantic); a failed issuer
        # discovery is a TokenRequestError. Neither message carries a secret.
        raise AuthModeError(
            "auth_config_incomplete",
            "oauth2 mode could not complete from its settings; check the "
            "TRINO_CONNECTOR_OAUTH2_* settings and the token endpoint",
        ) from exc


def _kerberos_factory() -> Callable[..., httpx.Auth] | None:
    """The SDK's ``kerberos_auth`` factory when the installed SDK carries it.

    The released pin has no ``scion_sdk.auth.kerberos`` module yet; the
    lookup stays lazy so the connector imports against its released pin and
    the mode activates with the release that carries the helper.
    """
    try:
        from scion_sdk.auth import kerberos as kerberos_module
    except ImportError:
        return None
    factory = getattr(kerberos_module, "kerberos_auth", None)
    return factory if callable(factory) else None


def _kerberos_auth() -> httpx.Auth:
    """Mode ``kerberos``: SPNEGO Negotiate through the SDK Kerberos helper."""
    factory = _kerberos_factory()
    if factory is None:
        raise AuthModeError(
            "auth_mode_not_implemented",
            "kerberos mode needs the SDK Kerberos helper; the installed "
            "scion-sdk release does not carry it yet, so upgrade to the "
            "release that ships scion_sdk.auth.kerberos",
        )
    principal = _setting("TRINO_CONNECTOR_KERBEROS_PRINCIPAL")
    keytab_ref = _setting("TRINO_CONNECTOR_KERBEROS_KEYTAB_REF")
    cache = _setting("TRINO_CONNECTOR_KERBEROS_CACHE")
    if not principal or bool(keytab_ref) == bool(cache):
        raise AuthModeError(
            "auth_config_incomplete",
            "kerberos mode needs TRINO_CONNECTOR_KERBEROS_PRINCIPAL and "
            "exactly one of TRINO_CONNECTOR_KERBEROS_KEYTAB_REF or "
            "TRINO_CONNECTOR_KERBEROS_CACHE",
        )
    try:
        return factory(
            principal=principal,
            keytab_ref=keytab_ref,
            cache=cache,
            service=_setting("TRINO_CONNECTOR_KERBEROS_SERVICE") or "HTTP",
            host=_setting("TRINO_CONNECTOR_KERBEROS_HOST"),
        )
    except (AuthError, ValueError, RuntimeError) as exc:
        # The SDK helper validates its settings at construction; a refusal
        # there is a configuration refusal. Never re-raise its text.
        raise _credential_error(
            "TRINO_CONNECTOR_KERBEROS_PRINCIPAL, "
            "TRINO_CONNECTOR_KERBEROS_KEYTAB_REF and "
            "TRINO_CONNECTOR_KERBEROS_CACHE"
        ) from exc


def _certificate_auth(tls: ResolvedTLSProfile) -> httpx.Auth:
    """Mode ``certificate``: mutual TLS from the SDK TLS profile; no header auth."""
    if tls.client_cert_path is None and tls.client_bundle_path is None:
        raise AuthModeError(
            "auth_config_incomplete",
            "certificate mode needs a client certificate: set "
            "TRINO_CLIENT_CERT and TRINO_CLIENT_KEY (or their _REF forms)",
        )
    return httpx.Auth()


def _build_auth(mode: str, tls: ResolvedTLSProfile, resources: ExitStack) -> httpx.Auth:
    """The ``httpx.Auth`` for one mode; the delegation path stays caller-driven."""
    if mode == "none":
        return _none_auth()
    if mode == "basic":
        return _basic_auth()
    if mode == "jwt":
        return _jwt_auth()
    if mode == "oauth2":
        token_tls = resolve_tls_profile("oidc")
        resources.callback(token_tls.cleanup)
        return _oauth2_auth(token_tls)
    if mode == "kerberos":
        return _kerberos_auth()
    return _certificate_auth(tls)


def get_client() -> ApiClientTrino:
    """Build one client; the configured mode resolves the credentials server-side."""
    global _client, _resources
    if _client is not None:
        return _client
    load_config()
    base_url = setting("TRINO_CONNECTOR_BASE_URL", "")
    if not base_url:
        raise ValueError("TRINO_CONNECTOR_BASE_URL is required")
    mode = _auth_mode()
    trino_user = str(setting("TRINO_CONNECTOR_USER", "") or "").strip()
    if not trino_user and mode != "none":
        raise ValueError("TRINO_CONNECTOR_USER is required (the Trino access identity)")
    with ExitStack() as resources:
        tls = resolve_tls_profile("trino")
        resources.callback(tls.cleanup)
        try:
            delegation = DelegationSettings.from_settings()
        except (ValueError, RuntimeError) as exc:
            # The SDK lists the missing OIDC settings; no secret value is in
            # that message. Re-raise it as the one named auth refusal.
            raise AuthModeError(
                "auth_config_incomplete",
                "delegation is enabled but its OIDC settings do not resolve; "
                "check ENABLE_DELEGATION, OIDC_TOKEN_URL, OIDC_CLIENT_ID, "
                "OIDC_CLIENT_SECRET_REF, and AUDIENCE",
            ) from exc
        if delegation.enabled:
            token_tls = resolve_tls_profile("oidc")
            resources.callback(token_tls.cleanup)
            token_client = build_http_client(
                HttpClientOptions(base_url=delegation.token_endpoint, tls=token_tls)
            )
            resources.callback(token_client.close)
            auth = DelegatedTokenAuth(delegation, http_client=token_client)
        else:
            auth = _build_auth(mode, tls, resources)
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
