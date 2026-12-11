"""Per-mode authentication headers and named refusals (R014-R020, R021).

Each mode is proven through the real auth resolution over a recording mock
transport: the exact outbound headers per mode, ``none`` sending no
Authorization header at all, and every misconfiguration refusing with one
named code and a message that never carries a secret value. The wiring tests
(R014) enter through a served MCP tool: the mode dispatch happens on the real
tool call path and its refusal renders as a bounded error payload.
"""

import base64
import sys
from types import ModuleType
from unittest.mock import MagicMock

import httpx
import pytest

from tests.conftest import (
    TRINO_BASE_URL,
    TRINO_TEST_USER,
    call_tool,
    result_payload,
    statement_page,
)
from trino_connector.api import ApiClientTrino

pytestmark = [
    pytest.mark.spec("CONN-TRINO-CONNECTOR-R014"),
    pytest.mark.spec("CONN-TRINO-CONNECTOR-R015"),
    pytest.mark.spec("CONN-TRINO-CONNECTOR-R016"),
    pytest.mark.spec("CONN-TRINO-CONNECTOR-R017"),
    pytest.mark.spec("CONN-TRINO-CONNECTOR-R018"),
    pytest.mark.spec("CONN-TRINO-CONNECTOR-R019"),
    pytest.mark.spec("CONN-TRINO-CONNECTOR-R020"),
]

BASIC_USER = "lane-basic-user"
BASIC_PASSWORD = "lane-basic-password"
JWT_TOKEN = "lane-jwt-token"
OAUTH_TOKEN = "lane-oauth-access-token"  # sanitizer:ignore - synthetic fixture value, never a credential
OAUTH_CLIENT_SECRET = "lane-oauth-client-secret"  # sanitizer:ignore - synthetic fixture value, never a credential

CATALOG_PAGE = statement_page(
    state="FINISHED", columns=["catalog_name"], data=[["memory"]]
)


@pytest.fixture
def mode_client(monkeypatch):
    """``get_client`` over a recording mock transport; the real auth flow runs."""
    import trino_connector.auth as auth_module

    state = {"seen": []}

    def handler(request):
        state["seen"].append(request)
        return httpx.Response(200, json=CATALOG_PAGE)

    def factory(**kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return ApiClientTrino(**kwargs)

    monkeypatch.setattr(auth_module, "load_config", lambda: None)
    monkeypatch.setattr(auth_module, "resolve_tls_profile", lambda name: MagicMock())
    monkeypatch.setattr(auth_module, "ApiClientTrino", factory)
    monkeypatch.setenv("TRINO_CONNECTOR_BASE_URL", TRINO_BASE_URL)
    monkeypatch.setenv("TRINO_CONNECTOR_USER", TRINO_TEST_USER)
    monkeypatch.setenv("ENABLE_DELEGATION", "false")
    monkeypatch.delenv("TRINO_CONNECTOR_AUTH_MODE", raising=False)
    auth_module.close_client()
    yield auth_module, state, monkeypatch
    auth_module.close_client()


def _stub_sdk_kerberos(monkeypatch, factory):
    """Point ``scion_sdk.auth.kerberos`` at a stub, or block it with ``None``.

    The released pin carries no helper module; the stub proves the mapping
    and the blocked module proves the named refusal, whichever release the
    environment installs.
    """
    import scion_sdk.auth as sdk_auth

    if factory is None:
        monkeypatch.delattr(sdk_auth, "kerberos", raising=False)
        monkeypatch.setitem(sys.modules, "scion_sdk.auth.kerberos", None)
        return
    module = ModuleType("scion_sdk.auth.kerberos")
    module.kerberos_auth = factory
    monkeypatch.setattr(sdk_auth, "kerberos", module, raising=False)
    monkeypatch.setitem(sys.modules, "scion_sdk.auth.kerberos", module)


def _trino_request(mode_client):
    """One recorded outbound request from the mode-resolved client."""
    auth_module, state, _ = mode_client
    client = auth_module.get_client()
    assert client.list_catalogs() == {
        "catalogs": [{"name": "memory", "connector_id": None, "connector_name": None}]
    }
    assert len(state["seen"]) == 1
    return state["seen"][0]


@pytest.mark.spec("CONN-TRINO-CONNECTOR-R015")
def test_none_mode_sends_no_authorization_header(mode_client):
    """Default mode: identity headers only, no Authorization header."""
    auth_module, _, monkeypatch = mode_client
    monkeypatch.delenv("TRINO_CONNECTOR_AUTH_MODE", raising=False)
    request = _trino_request(mode_client)
    assert "authorization" not in request.headers
    assert request.headers["x-trino-user"] == TRINO_TEST_USER
    assert request.headers["x-trino-source"] == "trino-connector"


@pytest.mark.spec("CONN-TRINO-CONNECTOR-R015")
def test_none_mode_without_an_identity_sends_no_user_header(mode_client):
    """The identity header is optional in the default mode: unset user, no header."""
    auth_module, _, monkeypatch = mode_client
    monkeypatch.delenv("TRINO_CONNECTOR_AUTH_MODE", raising=False)
    monkeypatch.delenv("TRINO_CONNECTOR_USER")
    request = _trino_request(mode_client)
    assert "authorization" not in request.headers
    assert "x-trino-user" not in request.headers
    assert request.headers["x-trino-source"] == "trino-connector"


@pytest.mark.spec("CONN-TRINO-CONNECTOR-R016")
def test_basic_mode_sends_basic_header(mode_client):
    """Basic mode: user from a reference, password from a reference."""
    _, _, monkeypatch = mode_client
    monkeypatch.setenv("TRINO_CONNECTOR_AUTH_MODE", "basic")
    monkeypatch.setenv("TRINO_CONNECTOR_BASIC_USER_REF", "env://LANE_BASIC_USER")
    monkeypatch.setenv(
        "TRINO_CONNECTOR_BASIC_PASSWORD_REF", "env://LANE_BASIC_PASSWORD"
    )
    monkeypatch.setenv("LANE_BASIC_USER", BASIC_USER)
    monkeypatch.setenv("LANE_BASIC_PASSWORD", BASIC_PASSWORD)
    request = _trino_request(mode_client)
    expected = base64.b64encode(f"{BASIC_USER}:{BASIC_PASSWORD}".encode()).decode()
    assert request.headers["authorization"] == f"Basic {expected}"
    assert request.headers["x-trino-user"] == TRINO_TEST_USER


@pytest.mark.spec("CONN-TRINO-CONNECTOR-R017")
def test_jwt_mode_sends_bearer_header(mode_client):
    """jwt mode: a bearer token from one secret reference."""
    _, _, monkeypatch = mode_client
    monkeypatch.setenv("TRINO_CONNECTOR_AUTH_MODE", "jwt")
    monkeypatch.setenv("TRINO_CONNECTOR_JWT_REF", "env://LANE_JWT_TOKEN")
    monkeypatch.setenv("LANE_JWT_TOKEN", JWT_TOKEN)
    request = _trino_request(mode_client)
    assert request.headers["authorization"] == f"Bearer {JWT_TOKEN}"


@pytest.mark.spec("CONN-TRINO-CONNECTOR-R018")
def test_oauth2_mode_mints_and_sends_a_bearer_token(mode_client, monkeypatch):
    """oauth2 mode: client-credentials grant, then a bearer header."""
    import scion_sdk.auth.oidc as oidc_module

    auth_module, state, _ = mode_client
    monkeypatch.setenv("TRINO_CONNECTOR_AUTH_MODE", "oauth2")
    monkeypatch.setenv(
        "TRINO_CONNECTOR_OAUTH2_TOKEN_URL", "https://idp.test.invalid/token"
    )
    monkeypatch.setenv("TRINO_CONNECTOR_OAUTH2_CLIENT_ID", "lane-client")
    monkeypatch.setenv(
        "TRINO_CONNECTOR_OAUTH2_CLIENT_SECRET_REF", "env://LANE_OAUTH_SECRET"
    )
    monkeypatch.setenv("LANE_OAUTH_SECRET", OAUTH_CLIENT_SECRET)

    token_seen = []

    def token_transport(request):
        token_seen.append(request)
        return httpx.Response(
            200,
            json={
                "access_token": OAUTH_TOKEN,
                "token_type": "Bearer",
                "expires_in": 300,
            },
        )

    def token_client_factory(options, **_kwargs):
        return httpx.Client(transport=httpx.MockTransport(token_transport))

    monkeypatch.setattr(oidc_module, "build_http_client", token_client_factory)

    client = auth_module.get_client()
    assert client.list_catalogs()["catalogs"]
    assert len(token_seen) == 1
    assert token_seen[0].method == "POST"
    assert str(token_seen[0].url) == "https://idp.test.invalid/token"
    assert b"grant_type=client_credentials" in token_seen[0].content
    trino_request = state["seen"][0]
    assert trino_request.headers["authorization"] == f"Bearer {OAUTH_TOKEN}"


@pytest.mark.spec("CONN-TRINO-CONNECTOR-R019")
def test_kerberos_mode_builds_from_the_sdk_helper(mode_client, monkeypatch):
    """kerberos mode: the settings map onto the SDK helper and its auth travels."""
    auth_module, _, _ = mode_client
    recorded: dict = {}

    def fake_kerberos_auth(**kwargs):
        recorded.update(kwargs)

        class _Negotiate(httpx.Auth):
            def auth_flow(self, request):
                request.headers["Authorization"] = "Negotiate lane-token"
                yield request

        return _Negotiate()

    _stub_sdk_kerberos(monkeypatch, fake_kerberos_auth)
    monkeypatch.setenv("TRINO_CONNECTOR_AUTH_MODE", "kerberos")
    monkeypatch.setenv("TRINO_CONNECTOR_KERBEROS_PRINCIPAL", "lane-svc@EXAMPLE")
    monkeypatch.setenv("TRINO_CONNECTOR_KERBEROS_KEYTAB_REF", "env://LANE_KEYTAB")
    monkeypatch.setenv("TRINO_CONNECTOR_KERBEROS_SERVICE", "trino")
    monkeypatch.setenv("TRINO_CONNECTOR_KERBEROS_HOST", "trino.example.test")
    request = _trino_request(mode_client)
    assert recorded == {
        "principal": "lane-svc@EXAMPLE",
        "keytab_ref": "env://LANE_KEYTAB",
        "cache": "",
        "service": "trino",
        "host": "trino.example.test",
    }
    assert request.headers["authorization"] == "Negotiate lane-token"


@pytest.mark.spec("CONN-TRINO-CONNECTOR-R019")
def test_kerberos_mode_refuses_when_the_sdk_helper_is_absent(mode_client):
    """Without the SDK helper the mode refuses by name and sends nothing."""
    auth_module, state, monkeypatch = mode_client
    _stub_sdk_kerberos(monkeypatch, None)
    monkeypatch.setenv("TRINO_CONNECTOR_AUTH_MODE", "kerberos")
    with pytest.raises(auth_module.AuthModeError) as exc_info:
        auth_module.get_client()
    assert exc_info.value.code == "auth_mode_not_implemented"
    assert "scion_sdk.auth.kerberos" in exc_info.value.message
    assert state["seen"] == []


@pytest.mark.spec("CONN-TRINO-CONNECTOR-R019")
def test_kerberos_mode_refuses_an_incomplete_configuration(mode_client):
    """The principal and exactly one credential source are required."""
    auth_module, state, monkeypatch = mode_client
    _stub_sdk_kerberos(monkeypatch, lambda **kwargs: httpx.Auth())
    monkeypatch.setenv("TRINO_CONNECTOR_AUTH_MODE", "kerberos")
    with pytest.raises(auth_module.AuthModeError) as exc_info:
        auth_module.get_client()
    assert exc_info.value.code == "auth_config_incomplete"
    assert state["seen"] == []


@pytest.mark.spec("CONN-TRINO-CONNECTOR-R020")
def test_certificate_mode_needs_a_client_certificate(mode_client):
    """certificate mode: the TLS profile must carry a client certificate."""
    auth_module, state, monkeypatch = mode_client
    monkeypatch.setenv("TRINO_CONNECTOR_AUTH_MODE", "certificate")
    empty_profile = MagicMock()
    empty_profile.client_cert_path = None
    empty_profile.client_bundle_path = None
    monkeypatch.setattr(auth_module, "resolve_tls_profile", lambda name: empty_profile)
    with pytest.raises(auth_module.AuthModeError) as exc_info:
        auth_module.get_client()
    assert exc_info.value.code == "auth_config_incomplete"
    assert state["seen"] == []


@pytest.mark.spec("CONN-TRINO-CONNECTOR-R020")
def test_certificate_mode_with_a_certificate_sends_no_header(mode_client):
    """With a client certificate the transport authenticates; no header auth."""
    auth_module, _, monkeypatch = mode_client
    monkeypatch.setenv("TRINO_CONNECTOR_AUTH_MODE", "certificate")
    profile = MagicMock()
    profile.client_cert_path = "/nonexistent/client.crt"
    profile.client_key_path = "/nonexistent/client.key"
    profile.client_bundle_path = None
    monkeypatch.setattr(auth_module, "resolve_tls_profile", lambda name: profile)
    request = _trino_request(mode_client)
    assert "authorization" not in request.headers


@pytest.mark.spec("CONN-TRINO-CONNECTOR-R014")
def test_unknown_mode_refuses_with_named_code(mode_client):
    auth_module, _, monkeypatch = mode_client
    monkeypatch.setenv("TRINO_CONNECTOR_AUTH_MODE", "magic")
    with pytest.raises(auth_module.AuthModeError) as exc_info:
        auth_module.get_client()
    assert exc_info.value.code == "auth_mode_unknown"
    assert "magic" not in exc_info.value.message


def test_incomplete_configs_refuse_without_secret_values(mode_client):
    """Every missing-setting refusal names its settings and leaks no value."""
    auth_module, _, monkeypatch = mode_client

    cases = [
        ("basic", {}, "auth_config_incomplete"),
        ("jwt", {}, "auth_config_incomplete"),
        (
            "jwt",
            {"TRINO_CONNECTOR_JWT_REF": "not-a-reference"},
            "auth_config_incomplete",
        ),
        (
            "oauth2",
            {
                "TRINO_CONNECTOR_OAUTH2_TOKEN_URL": "https://idp.test.invalid/token",
                "TRINO_CONNECTOR_OAUTH2_ISSUER": "https://idp.test.invalid",
            },
            "auth_config_incomplete",
        ),
        ("oauth2", {}, "auth_config_incomplete"),
    ]
    for mode, extra, expected in cases:
        auth_module.close_client()
        monkeypatch.setenv("TRINO_CONNECTOR_AUTH_MODE", mode)
        for name in (
            "TRINO_CONNECTOR_BASIC_USER_REF",
            "TRINO_CONNECTOR_BASIC_PASSWORD_REF",
            "TRINO_CONNECTOR_JWT_REF",
            "TRINO_CONNECTOR_OAUTH2_TOKEN_URL",
            "TRINO_CONNECTOR_OAUTH2_ISSUER",
            "TRINO_CONNECTOR_OAUTH2_CLIENT_ID",
            "TRINO_CONNECTOR_OAUTH2_CLIENT_SECRET_REF",
        ):
            monkeypatch.delenv(name, raising=False)
        for name, value in extra.items():
            monkeypatch.setenv(name, value)
        with pytest.raises(auth_module.AuthModeError) as exc_info:
            auth_module.get_client()
        assert exc_info.value.code == expected, mode
        assert "not-a-reference" not in exc_info.value.message


async def test_served_tool_runs_the_mode_dispatch(trino_tool_server, monkeypatch):
    """Wiring: a served tool call resolves the configured mode on its path."""
    server, state = trino_tool_server
    monkeypatch.delenv("TRINO_CONNECTOR_AUTH_MODE", raising=False)
    state["handler"] = lambda request: httpx.Response(200, json=CATALOG_PAGE)
    payload = result_payload(await call_tool(server, "trino_list_catalogs", {}))
    assert payload["catalogs"] == [
        {"name": "memory", "connector_id": None, "connector_name": None}
    ]


async def test_served_tool_renders_a_named_refusal(trino_tool_server, monkeypatch):
    """Hot-path proof: the refusal code reaches the caller as an error payload."""
    server, state = trino_tool_server
    _stub_sdk_kerberos(monkeypatch, None)
    monkeypatch.setenv("TRINO_CONNECTOR_AUTH_MODE", "kerberos")
    state["handler"] = lambda request: pytest.fail("no request may be sent")
    payload = result_payload(await call_tool(server, "trino_list_catalogs", {}))
    assert payload["error"]["code"] == "auth_mode_not_implemented"
    assert "kerberos" in payload["error"]["message"]
