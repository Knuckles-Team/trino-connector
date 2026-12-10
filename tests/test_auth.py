"""Credential-boundary tests for the Trino auth resolution (CONN-TRINO-CONNECTOR-R001).

The client is built from server-side settings only: base URL, the Trino
access identity, and the configured authentication mode. No tool parameter
can carry a credential or identity. TLS and token cleanup must survive every
failure path.
"""

from unittest.mock import MagicMock, patch

import httpx
import pytest
from scion_sdk.auth.delegation import DelegatedTokenAuth

import trino_connector.auth as auth_module

pytestmark = pytest.mark.spec("CONN-TRINO-CONNECTOR-R001")


@pytest.fixture(autouse=True)
def configured_client(monkeypatch):
    auth_module.close_client()
    monkeypatch.setattr(auth_module, "load_config", lambda: None)
    monkeypatch.setenv("TRINO_CONNECTOR_BASE_URL", "https://service.example.invalid")
    monkeypatch.setenv("TRINO_CONNECTOR_USER", "analyst")
    monkeypatch.setenv("TRINO_CONNECTOR_AUTH_MODE", "jwt")
    monkeypatch.setenv("TRINO_CONNECTOR_JWT_REF", "env://SCAFFOLD_TEST_TOKEN")
    monkeypatch.setenv("SCAFFOLD_TEST_TOKEN", "test-token")
    monkeypatch.setenv("ENABLE_DELEGATION", "false")
    monkeypatch.delenv("TRINO_CONNECTOR_ALLOW_PLAINTEXT", raising=False)
    yield
    auth_module.close_client()


@pytest.mark.concept("TRINO-005")
def test_client_resolves_reference_and_cleans_up():
    tls = MagicMock()
    with (
        patch.object(auth_module, "resolve_tls_profile", return_value=tls),
        patch.object(auth_module, "ApiClientTrino") as client_cls,
    ):
        client = auth_module.get_client()
        assert auth_module.get_client() is client
        kwargs = client_cls.call_args.kwargs
        assert kwargs["trino_user"] == "analyst"
        request = httpx.Request("GET", "https://service.example.invalid")
        authorized = next(kwargs["auth"].auth_flow(request))
        assert authorized.headers["Authorization"] == "Bearer test-token"
        assert "test-token" not in repr(kwargs["auth"])
        assert "token" not in kwargs
        assert "trino_user" not in client_cls.call_args.kwargs.get("headers", {})
        assert kwargs["allow_plaintext"] is False
        auth_module.close_client()
        client.close.assert_called_once()
        tls.cleanup.assert_called_once()


@pytest.mark.concept("TRINO-005")
def test_trino_user_required(monkeypatch):
    with patch.object(auth_module, "resolve_tls_profile"):
        for missing in ("", "   "):
            auth_module.close_client()
            monkeypatch.setenv("TRINO_CONNECTOR_USER", missing)
            with pytest.raises(ValueError, match="TRINO_CONNECTOR_USER is required"):
                auth_module.get_client()


@pytest.mark.parametrize("value, expected", [("true", True), ("false", False)])
def test_plaintext_setting_is_explicit(monkeypatch, value, expected):
    monkeypatch.setenv("TRINO_CONNECTOR_ALLOW_PLAINTEXT", value)
    with (
        patch.object(auth_module, "resolve_tls_profile") as profile,
        patch.object(auth_module, "ApiClientTrino") as client_cls,
    ):
        auth_module.get_client()
        assert client_cls.call_args.kwargs["allow_plaintext"] is expected
        assert client_cls.call_args.kwargs["tls_profile"] is profile.return_value


def test_literal_credential_rejected_and_tls_cleaned(monkeypatch):
    """A malformed reference refuses with the named code; no value leaks."""
    monkeypatch.setenv("TRINO_CONNECTOR_JWT_REF", "not-a-reference")
    tls = MagicMock()
    with patch.object(auth_module, "resolve_tls_profile", return_value=tls):
        with pytest.raises(auth_module.AuthModeError) as exc_info:
            auth_module.get_client()
    assert exc_info.value.code == "auth_config_incomplete"
    assert "not-a-reference" not in str(exc_info.value)
    tls.cleanup.assert_called_once()
    assert auth_module._client is None


def test_failed_client_creation_cleans_tls():
    tls = MagicMock()
    with (
        patch.object(auth_module, "resolve_tls_profile", return_value=tls),
        patch.object(auth_module, "ApiClientTrino", side_effect=ValueError("invalid")),
        pytest.raises(ValueError, match="invalid"),
    ):
        auth_module.get_client()
    tls.cleanup.assert_called_once()
    assert auth_module._client is None


@pytest.mark.spec("CONN-TRINO-CONNECTOR-R021")
def test_delegation_uses_per_request_auth(monkeypatch):
    """Delegation keeps precedence over the static mode (CONN-TRINO-CONNECTOR-R021)."""
    monkeypatch.setenv("ENABLE_DELEGATION", "true")
    monkeypatch.setenv("TRINO_CONNECTOR_AUTH_MODE", "jwt")
    monkeypatch.setenv("OIDC_TOKEN_URL", "https://identity.example.invalid/token")
    monkeypatch.setenv("OIDC_CLIENT_ID", "test-client")
    monkeypatch.setenv("OIDC_CLIENT_SECRET_REF", "env://SCAFFOLD_TEST_TOKEN")
    monkeypatch.setenv("AUDIENCE", "test-service")
    token_client = MagicMock()
    tls = MagicMock()
    with (
        patch.object(auth_module, "resolve_tls_profile", return_value=tls),
        patch.object(auth_module, "build_http_client", return_value=token_client),
        patch.object(auth_module, "ApiClientTrino") as client_cls,
        patch.object(auth_module, "bearer_auth") as fixed_auth,
    ):
        auth_module.get_client()
        assert isinstance(client_cls.call_args.kwargs["auth"], DelegatedTokenAuth)
        assert client_cls.call_args.kwargs["trino_user"] == "analyst"
        fixed_auth.assert_not_called()
        auth_module.close_client()
        token_client.close.assert_called_once()


@pytest.mark.spec("CONN-TRINO-CONNECTOR-R021")
def test_misconfigured_delegation_refuses_with_named_code(monkeypatch):
    """An enabled delegation with missing OIDC settings refuses by name."""
    monkeypatch.setenv("ENABLE_DELEGATION", "true")
    monkeypatch.delenv("OIDC_TOKEN_URL", raising=False)
    monkeypatch.delenv("OIDC_CLIENT_ID", raising=False)
    monkeypatch.delenv("OIDC_CLIENT_SECRET_REF", raising=False)
    monkeypatch.delenv("AUDIENCE", raising=False)
    tls = MagicMock()
    with (
        patch.object(auth_module, "resolve_tls_profile", return_value=tls),
        pytest.raises(auth_module.AuthModeError) as exc_info,
    ):
        auth_module.get_client()
    assert exc_info.value.code == "auth_config_incomplete"
    assert "OIDC_TOKEN_URL" in exc_info.value.message
    tls.cleanup.assert_called_once()
    assert auth_module._client is None
