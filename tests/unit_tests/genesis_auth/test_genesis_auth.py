"""Unit tests for the standalone Genesis AI OIDC authentication package."""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
import io
import json
from threading import Event
import time
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import portalocker
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from jiuwenswarm.genesis_auth.config import (
    GenesisAuthConfig,
    load_genesis_auth_config,
    prefer_ipv4_loopback,
    save_genesis_auth_config,
)
from jiuwenswarm.genesis_auth.errors import GenesisAuthError
from jiuwenswarm.genesis_auth.oidc import GenesisAuthService, _compute_pkce_challenge
from jiuwenswarm.genesis_auth.router import dispatch_genesis_auth_request
from jiuwenswarm.genesis_auth.store import GenesisSessionRecord, GenesisSessionStore, GenesisUserProfile


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _int_b64url(value: int) -> str:
    byte_len = max(1, (value.bit_length() + 7) // 8)
    return _b64url(value.to_bytes(byte_len, "big"))


def _generate_rsa_pair() -> tuple[rsa.RSAPrivateKey, dict[str, Any]]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_numbers = private_key.public_key().public_numbers()
    jwk = {
        "kty": "RSA",
        "kid": "test-key-1",
        "use": "sig",
        "alg": "RS256",
        "n": _int_b64url(pub_numbers.n),
        "e": _int_b64url(pub_numbers.e),
    }
    return private_key, {"keys": [jwk]}


def _sign_rs256_jwt(private_key: rsa.RSAPrivateKey, claims: dict[str, Any], kid: str = "test-key-1") -> str:
    header = {"alg": "RS256", "typ": "JWT", "kid": kid}
    h_seg = _b64url(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_seg = _b64url(json.dumps(claims, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_seg}.{p_seg}".encode("ascii")
    sig = private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return f"{h_seg}.{p_seg}.{_b64url(sig)}"


def _make_mock_client_factory(handler: Any) -> Any:
    transport = httpx.MockTransport(handler)

    def _factory(timeout: float) -> httpx.Client:
        return httpx.Client(transport=transport, timeout=timeout)

    return _factory


@pytest.fixture
def isolated_auth_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    import jiuwenswarm.common.paths as paths_mod

    monkeypatch.setenv("JIUWENSWARM_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GENESIS_AUTH_ISSUER", "http://127.0.0.1:9100/genesis-auth")
    monkeypatch.setenv("GENESIS_PLATFORM_BASE_URL", "http://127.0.0.1:8200")
    monkeypatch.setenv("GENESIS_AUTH_CLIENT_ID", "genesis-workpal-native")
    monkeypatch.setattr(paths_mod, "_workspace_base_dir", tmp_path)
    paths_mod.reset_path_caches()
    yield tmp_path
    paths_mod.reset_path_caches()


def test_prefer_ipv4_loopback_rewrites_localhost_only() -> None:
    assert prefer_ipv4_loopback("http://localhost:9100/genesis-auth") == "http://127.0.0.1:9100/genesis-auth"
    assert prefer_ipv4_loopback("http://[::1]:8200/api") == "http://127.0.0.1:8200/api"
    assert prefer_ipv4_loopback("https://auth.example.com/genesis-auth") == "https://auth.example.com/genesis-auth"


def test_config_persists_under_system_auth_dir(isolated_auth_env: Path) -> None:
    updated = save_genesis_auth_config(
        {
            "auth_issuer": "http://127.0.0.1:9200/genesis-auth/",
            "platform_base_url": "http://127.0.0.1:8200/",
            "client_id": "genesis-workpal-native",
            "scopes": "openid profile offline_access platform.models.invoke",
        },
    )
    assert updated.auth_issuer == "http://127.0.0.1:9200/genesis-auth"
    assert (isolated_auth_env / "auth" / "genesis_config.json").exists()
    assert not (isolated_auth_env / "profile").exists()

    reloaded = load_genesis_auth_config()
    assert reloaded.client_id == "genesis-workpal-native"
    assert "platform.models.invoke" in reloaded.scopes


def test_workpal_loads_legacy_defaults_without_replacing_custom_client(
    isolated_auth_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GENESIS_AUTH_CLIENT_ID", "genesis-worker-native")
    assert load_genesis_auth_config().client_id == "genesis-workpal-native"

    path = isolated_auth_env / "auth" / "genesis_config.json"
    path.write_text('{"client_id": "genesis-worker-native"}', encoding="utf-8")
    assert load_genesis_auth_config().client_id == "genesis-workpal-native"

    save_genesis_auth_config({"client_id": "custom-client"})
    assert load_genesis_auth_config().client_id == "custom-client"

    save_genesis_auth_config({"client_id": "genesis-worker-native"})
    assert json.loads(path.read_text(encoding="utf-8"))["client_id"] == "genesis-workpal-native"


def test_full_pkce_login_and_session_sanitization(isolated_auth_env: Path) -> None:
    private_key, jwks = _generate_rsa_pair()
    issuer = "http://127.0.0.1:9100/genesis-auth"
    captured_token_form: dict[str, str] = {}
    captured_nonce: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/.well-known/openid-configuration"):
            return httpx.Response(
                200,
                json={
                    "issuer": issuer,
                    "authorization_endpoint": f"{issuer}/oauth2/authorize",
                    "token_endpoint": f"{issuer}/oauth2/token",
                    "jwks_uri": f"{issuer}/oauth2/jwks",
                    "userinfo_endpoint": f"{issuer}/userinfo",
                    "revocation_endpoint": f"{issuer}/oauth2/revoke",
                    "end_session_endpoint": f"{issuer}/connect/logout",
                },
            )
        if url.endswith("/oauth2/jwks"):
            return httpx.Response(200, json=jwks)
        if url.endswith("/oauth2/token"):
            body = parse_qs(request.content.decode("utf-8"))
            for key, values in body.items():
                captured_token_form[key] = values[0]
            id_token = _sign_rs256_jwt(
                private_key,
                {
                    "iss": issuer,
                    "sub": "user-uuid-123",
                    "aud": "genesis-workpal-native",
                    "nonce": captured_nonce[0],
                    "sid": "sid-abc",
                    "exp": int(time.time()) + 600,
                },
            )
            return httpx.Response(
                200,
                json={
                    "access_token": "secret-access-token-xyz",
                    "refresh_token": "secret-refresh-token-1",
                    "id_token": id_token,
                    "token_type": "Bearer",
                    "expires_in": 600,
                    "scope": "openid profile offline_access",
                },
            )
        if url.endswith("/userinfo"):
            return httpx.Response(
                200,
                json={
                    "sub": "user-uuid-123",
                    "name": "张三",
                    "preferred_username": "zhangsan",
                    "email": "zhangsan@example.com",
                    "tenant_name": "启元研发中心",
                },
            )
        if url.endswith("/api/v1/health"):
            return httpx.Response(200, json={"status": "ok"})
        if url.endswith("/api/model-gateway/v1/models"):
            return httpx.Response(200, json={"data": []})
        return httpx.Response(404)

    store = GenesisSessionStore()
    service = GenesisAuthService(store=store, http_client_factory=_make_mock_client_factory(handler))

    started = service.start_login(request_origin="http://127.0.0.1:5173")
    parsed_auth = urlparse(started["authorize_url"])
    params = {k: v[0] for k, v in parse_qs(parsed_auth.query).items()}
    captured_nonce.append(params["nonce"])
    assert params["code_challenge_method"] == "S256"
    assert params["redirect_uri"] == "http://127.0.0.1:5173/api/genesis/auth/callback"

    ok, record, err = service.complete_callback({"code": "auth-code-001", "state": params["state"]})
    assert ok is True
    assert err is None
    assert record is not None
    assert record.user.display_name == "张三"
    assert record.user.tenant_name == "启元研发中心"
    assert record.platform_connected is True
    assert record.model_gateway_ready is True
    assert _compute_pkce_challenge(captured_token_form["code_verifier"]) == params["code_challenge"]

    # Public status must never expose raw tokens.
    status = service.get_status(request_origin="http://127.0.0.1:5173")
    serialized = json.dumps(status, ensure_ascii=False)
    assert status["authenticated"] is True
    assert "secret-access-token-xyz" not in serialized
    assert "secret-refresh-token-1" not in serialized
    assert service.get_valid_access_token() == "secret-access-token-xyz"

    # Replaying the same state must be rejected.
    replay_ok, _, replay_err = service.complete_callback({"code": "auth-code-001", "state": params["state"]})
    assert replay_ok is False
    assert replay_err is not None
    assert replay_err.code == "STATE_MISMATCH_OR_EXPIRED"


def test_graceful_errors_when_auth_unreachable_or_timeout(isolated_auth_env: Path) -> None:
    def connect_fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    service_down = GenesisAuthService(
        store=GenesisSessionStore(),
        http_client_factory=_make_mock_client_factory(connect_fail),
    )
    with pytest.raises(GenesisAuthError) as exc_info:
        service_down.start_login(request_origin="http://127.0.0.1:5173")
    assert exc_info.value.code == "AUTH_UNREACHABLE"
    assert exc_info.value.http_status == 503
    assert exc_info.value.hint

    def timeout_fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    service_slow = GenesisAuthService(
        store=GenesisSessionStore(),
        http_client_factory=_make_mock_client_factory(timeout_fail),
    )
    with pytest.raises(GenesisAuthError) as timeout_info:
        service_slow.start_login(request_origin="http://127.0.0.1:5173")
    assert timeout_info.value.code == "AUTH_TIMEOUT"
    assert timeout_info.value.http_status == 504


def test_callback_maps_user_cancelled_and_invalid_redirect_uri(isolated_auth_env: Path) -> None:
    issuer = "http://127.0.0.1:9100/genesis-auth"

    def discovery_only(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "issuer": issuer,
                "authorization_endpoint": f"{issuer}/oauth2/authorize",
                "token_endpoint": f"{issuer}/oauth2/token",
            },
        )

    service = GenesisAuthService(
        store=GenesisSessionStore(),
        http_client_factory=_make_mock_client_factory(discovery_only),
    )

    flow1 = service.start_login(request_origin="http://127.0.0.1:5173")
    state1 = parse_qs(urlparse(flow1["authorize_url"]).query)["state"][0]
    ok1, _, err1 = service.complete_callback({"state": state1, "error": "access_denied"})
    assert ok1 is False
    assert err1 is not None
    assert err1.code == "USER_CANCELLED"
    poll1 = service.poll_login(flow1["flow_id"])
    assert poll1["status"] == "cancelled"

    flow2 = service.start_login(request_origin="http://127.0.0.1:5173")
    state2 = parse_qs(urlparse(flow2["authorize_url"]).query)["state"][0]
    ok2, _, err2 = service.complete_callback(
        {
            "state": state2,
            "error": "invalid_redirect_uri",
            "error_description": "redirect_uri mismatch",
        },
    )
    assert ok2 is False
    assert err2 is not None
    assert err2.code == "INVALID_CLIENT_OR_REDIRECT"
    assert "http://127.0.0.1:5173/api/genesis/auth/callback" in err2.hint


def test_platform_offline_degrades_gracefully_after_login(isolated_auth_env: Path) -> None:
    private_key, jwks = _generate_rsa_pair()
    issuer = "http://127.0.0.1:9100/genesis-auth"
    nonce_holder: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/.well-known/openid-configuration"):
            return httpx.Response(
                200,
                json={
                    "issuer": issuer,
                    "authorization_endpoint": f"{issuer}/oauth2/authorize",
                    "token_endpoint": f"{issuer}/oauth2/token",
                    "jwks_uri": f"{issuer}/oauth2/jwks",
                },
            )
        if url.endswith("/oauth2/jwks"):
            return httpx.Response(200, json=jwks)
        if url.endswith("/oauth2/token"):
            id_token = _sign_rs256_jwt(
                private_key,
                {
                    "iss": issuer,
                    "sub": "user-offline-platform",
                    "aud": "genesis-workpal-native",
                    "nonce": nonce_holder[0],
                    "exp": int(time.time()) + 600,
                },
            )
            return httpx.Response(
                200,
                json={"access_token": "tok-1", "refresh_token": "ref-1", "id_token": id_token, "expires_in": 600},
            )
        if "/api/v1/health" in url:
            raise httpx.ConnectError("platform down", request=request)
        return httpx.Response(404)

    service = GenesisAuthService(
        store=GenesisSessionStore(),
        http_client_factory=_make_mock_client_factory(handler),
    )
    started = service.start_login(request_origin="http://127.0.0.1:5173")
    params = {k: v[0] for k, v in parse_qs(urlparse(started["authorize_url"]).query).items()}
    nonce_holder.append(params["nonce"])

    ok, record, err = service.complete_callback({"code": "ok-code", "state": params["state"]})
    assert ok is True
    assert err is None
    assert record is not None
    assert record.platform_connected is False
    assert "暂无法连接" in record.platform_status_message


def test_refresh_rotation_and_revocation_cleanup(isolated_auth_env: Path) -> None:
    private_key, jwks = _generate_rsa_pair()
    issuer = "http://127.0.0.1:9100/genesis-auth"
    nonce_holder: list[str] = []
    refresh_calls: list[str] = []
    refresh_mode = {"fail_invalid_grant": False, "network_down": False}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/.well-known/openid-configuration"):
            return httpx.Response(
                200,
                json={
                    "issuer": issuer,
                    "authorization_endpoint": f"{issuer}/oauth2/authorize",
                    "token_endpoint": f"{issuer}/oauth2/token",
                    "jwks_uri": f"{issuer}/oauth2/jwks",
                    "revocation_endpoint": f"{issuer}/oauth2/revoke",
                    "end_session_endpoint": f"{issuer}/connect/logout",
                },
            )
        if url.endswith("/oauth2/jwks"):
            return httpx.Response(200, json=jwks)
        if url.endswith("/oauth2/token"):
            form = {k: v[0] for k, v in parse_qs(request.content.decode("utf-8")).items()}
            if form.get("grant_type") == "authorization_code":
                id_token = _sign_rs256_jwt(
                    private_key,
                    {
                        "iss": issuer,
                        "sub": "user-rotate",
                        "aud": "genesis-workpal-native",
                        "nonce": nonce_holder[0],
                        "exp": int(time.time()) + 600,
                    },
                )
                return httpx.Response(
                    200,
                    json={"access_token": "at-1", "refresh_token": "rt-1", "id_token": id_token, "expires_in": 10},
                )
            refresh_calls.append(form["refresh_token"])
            if refresh_mode["network_down"]:
                raise httpx.ConnectError("auth offline", request=request)
            if refresh_mode["fail_invalid_grant"]:
                return httpx.Response(400, json={"error": "invalid_grant", "error_description": "revoked"})
            return httpx.Response(
                200,
                json={"access_token": "at-2", "refresh_token": "rt-2", "expires_in": 600},
            )
        if url.endswith("/oauth2/revoke"):
            return httpx.Response(200)
        if url.endswith("/api/v1/health"):
            return httpx.Response(200, json={"status": "ok"})
        return httpx.Response(404)

    store = GenesisSessionStore()
    service = GenesisAuthService(store=store, http_client_factory=_make_mock_client_factory(handler))
    started = service.start_login(request_origin="http://127.0.0.1:5173")
    params = {k: v[0] for k, v in parse_qs(urlparse(started["authorize_url"]).query).items()}
    nonce_holder.append(params["nonce"])
    ok, _, _ = service.complete_callback({"code": "c1", "state": params["state"]})
    assert ok is True

    # Refresh rotates refresh_token to rt-2.
    refreshed = service.refresh_session(force=True)
    assert refreshed.access_token == "at-2"
    assert refreshed.refresh_token == "rt-2"
    assert refresh_calls == ["rt-1"]

    # Transient network outage preserves local session.
    refresh_mode["network_down"] = True
    with pytest.raises(GenesisAuthError) as net_err:
        service.refresh_session(force=True)
    assert net_err.value.code == "AUTH_UNREACHABLE"
    assert store.load() is not None

    # Revoked refresh token clears local session cleanly.
    refresh_mode["network_down"] = False
    refresh_mode["fail_invalid_grant"] = True
    with pytest.raises(GenesisAuthError) as rev_err:
        service.refresh_session(force=True)
    assert rev_err.value.code == "SESSION_EXPIRED"
    assert store.load() is None


def _stored_workpal_session(store: GenesisSessionStore) -> GenesisSessionRecord:
    cfg = load_genesis_auth_config()
    record = GenesisSessionRecord(
        issuer=cfg.auth_issuer,
        client_id=cfg.client_id,
        access_token="workpal-access",
        refresh_token="workpal-refresh",
        expires_at=time.time() - 60,
        user=GenesisUserProfile(sub="account-a"),
    )
    store.save(record)
    return record


def test_workpal_requires_login_for_previous_client_session(isolated_auth_env: Path) -> None:
    store = GenesisSessionStore()
    session = _stored_workpal_session(store)
    store.save(replace(session, client_id="genesis-worker-native", expires_at=time.time() + 3600))
    service = GenesisAuthService(store=store)

    assert service.get_status()["status"] == "signed_out"
    with pytest.raises(GenesisAuthError) as inactive:
        service.get_valid_session()
    assert inactive.value.code == "SESSION_EXPIRED"
    with pytest.raises(GenesisAuthError) as refresh:
        service.refresh_session(force=True)
    assert refresh.value.code == "SESSION_EXPIRED"

    store.save(replace(session, expires_at=time.time() + 3600))
    assert service.get_status()["authenticated"]
    assert service.get_valid_session().client_id == "genesis-workpal-native"


@pytest.mark.parametrize(
    ("status_code", "payload", "error_code"),
    [
        (503, {"error": "temporarily_unavailable"}, "AUTH_SERVER_ERROR"),
        (429, {"error": "slow_down"}, "AUTH_SERVER_ERROR"),
        (404, {"code": "invalid_grant"}, "AUTH_SERVER_ERROR"),
        (401, {"error": "invalid_client"}, "INVALID_CLIENT_OR_REDIRECT"),
    ],
)
def test_refresh_retains_session_on_service_or_client_failure(
    isolated_auth_env: Path,
    status_code: int,
    payload: dict[str, str],
    error_code: str,
) -> None:
    store = GenesisSessionStore()
    original = _stored_workpal_session(store)

    def respond(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={
                "authorization_endpoint": f"{original.issuer}/oauth2/authorize",
                "token_endpoint": f"{original.issuer}/oauth2/token",
            })
        return httpx.Response(status_code, json=payload)

    service = GenesisAuthService(store, _make_mock_client_factory(respond))
    with pytest.raises(GenesisAuthError) as error:
        service.refresh_session()
    assert error.value.code == error_code
    assert store.load() == original
    assert service.get_status()["status"] == "needs_refresh"


def test_refresh_waits_for_exclusive_session_lock(
    isolated_auth_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = GenesisSessionStore()
    original = _stored_workpal_session(store)

    def unavailable(_lock: portalocker.Lock) -> None:
        raise portalocker.AlreadyLocked()

    def request_unexpected(_timeout: float) -> httpx.Client:
        pytest.fail("A refresh must wait for exclusive ownership of the local session")

    monkeypatch.setattr(portalocker.Lock, "acquire", unavailable)
    service = GenesisAuthService(store, request_unexpected)
    with pytest.raises(GenesisAuthError) as error:
        service.refresh_session()
    assert error.value.http_status == 503
    assert store.load() == original


def test_logout_clears_rotated_session_and_revokes_latest_credentials(
    isolated_auth_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = GenesisSessionStore()
    original = _stored_workpal_session(store)
    refresh_started, logout_started, allow_refresh = Event(), Event(), Event()
    revoked: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={
                "authorization_endpoint": f"{original.issuer}/oauth2/authorize",
                "token_endpoint": f"{original.issuer}/oauth2/token",
                "revocation_endpoint": f"{original.issuer}/oauth2/revoke",
            })
        if request.url.path.endswith("/token"):
            refresh_started.set()
            assert allow_refresh.wait(timeout=5)
            return httpx.Response(200, json={
                "access_token": "access-after-refresh",
                "refresh_token": "refresh-after-rotation",
                "expires_in": 600,
            })
        assert store.load() is None
        revoked.append(parse_qs(request.content.decode())["token"][0])
        return httpx.Response(200)

    factory = _make_mock_client_factory(respond)
    refresh_service = GenesisAuthService(store, factory)
    logout_service = GenesisAuthService(GenesisSessionStore(store.path), factory)
    acquire_session = logout_service._session_mutation

    @contextmanager
    def ready_to_logout():
        logout_started.set()
        with acquire_session() as lock_file:
            yield lock_file

    monkeypatch.setattr(logout_service, "_session_mutation", ready_to_logout)
    with ThreadPoolExecutor(max_workers=2) as pool:
        refresh = pool.submit(refresh_service.refresh_session)
        assert refresh_started.wait(timeout=5)
        logout = pool.submit(logout_service.logout)
        try:
            assert logout_started.wait(timeout=5)
        finally:
            allow_refresh.set()
        assert refresh.result(timeout=5).refresh_token == "refresh-after-rotation"
        assert logout.result(timeout=5)["revoked_remote"] is True
    assert revoked == ["refresh-after-rotation"]
    assert refresh_service.get_status()["status"] == "signed_out"


def test_logout_invalidates_pending_login_in_another_workpal_instance(
    isolated_auth_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = GenesisSessionStore()
    cfg = load_genesis_auth_config()
    login_service = GenesisAuthService(store)
    monkeypatch.setattr(login_service, "_fetch_discovery", lambda *_args, **_kwargs: {
        "authorization_endpoint": f"{cfg.auth_issuer}/oauth2/authorize",
    })
    monkeypatch.setattr(login_service, "_exchange_code", lambda *_args: {
        "access_token": "login-result",
        "refresh_token": "login-refresh-result",
        "expires_in": 600,
    })
    monkeypatch.setattr(login_service, "_verify_id_token", lambda *_args: {"sub": "user-login"})
    monkeypatch.setattr(login_service, "_build_user_profile", lambda *_args: GenesisUserProfile(sub="user-login"))
    monkeypatch.setattr(login_service, "_probe_platform_after_login", lambda *_args: (True, "", True))

    started = login_service.start_login()
    params = parse_qs(urlparse(started["authorize_url"]).query)
    logout_service = GenesisAuthService(GenesisSessionStore(store.path))
    assert logout_service.logout()["logged_out"]

    success, record, err = login_service.complete_callback({"code": "code", "state": params["state"][0]})

    assert not success
    assert record is None
    assert err is not None and err.code == "USER_CANCELLED"
    assert store.load() is None


def test_router_renders_graceful_html_on_callback_error(isolated_auth_env: Path) -> None:
    class _FakeHandler:
        def __init__(self, method: str, path: str, body: bytes = b"") -> None:
            self.command = method
            self.path = path
            self.headers = {"Host": "127.0.0.1:5173", "Content-Length": str(len(body))}
            self.rfile = io.BytesIO(body)
            self.wfile = io.BytesIO()
            self.status_code = 0
            self.response_headers: dict[str, str] = {}

        def send_response(self, status: int) -> None:
            self.status_code = status

        def send_header(self, key: str, value: str) -> None:
            self.response_headers[key.lower()] = value

        def end_headers(self) -> None:
            pass

    service = GenesisAuthService(store=GenesisSessionStore())
    fake = _FakeHandler("GET", "/api/genesis/auth/callback?error=access_denied&state=missing")
    handled = dispatch_genesis_auth_request(fake, urlparse(fake.path), service=service)
    assert handled is True
    assert fake.status_code == 400
    assert "text/html" in fake.response_headers.get("content-type", "")
    html_text = fake.wfile.getvalue().decode("utf-8")
    assert "已取消登录授权" in html_text
    assert "· 启元AI WorkPal</title>" in html_text
    assert "返回启元AI WorkPal</button>" in html_text
    assert "Traceback" not in html_text


def test_hydrates_display_name_from_platform_profile_and_refreshes_without_refresh_token(
    isolated_auth_env: Path,
) -> None:
    private_key, jwks = _generate_rsa_pair()
    issuer = "http://127.0.0.1:9100/genesis-auth"
    nonce_holder: list[str] = []
    profile_calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/.well-known/openid-configuration"):
            return httpx.Response(
                200,
                json={
                    "issuer": issuer,
                    "authorization_endpoint": f"{issuer}/oauth2/authorize",
                    "token_endpoint": f"{issuer}/oauth2/token",
                    "jwks_uri": f"{issuer}/oauth2/jwks",
                    "userinfo_endpoint": f"{issuer}/userinfo",
                },
            )
        if url.endswith("/oauth2/jwks"):
            return httpx.Response(200, json=jwks)
        if url.endswith("/oauth2/token"):
            # Simulate Spring Authorization Server public_native: minimal sub claim & no refresh_token.
            id_token = _sign_rs256_jwt(
                private_key,
                {
                    "iss": issuer,
                    "sub": "f87b5280-1111-2222-3333-444455556666",
                    "aud": "genesis-workpal-native",
                    "nonce": nonce_holder[0],
                    "exp": int(time.time()) + 600,
                },
            )
            return httpx.Response(
                200,
                json={
                    "access_token": "valid-public-access-token",
                    "id_token": id_token,
                    "token_type": "Bearer",
                    "expires_in": 600,
                },
            )
        if url.endswith("/userinfo"):
            return httpx.Response(200, json={"sub": "f87b5280-1111-2222-3333-444455556666"})
        if url.endswith("/api/v1/profile/me"):
            profile_calls["count"] += 1
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "id": "f87b5280-1111-2222-3333-444455556666",
                        "username": "caoshouling",
                        "nickname": "曹守岭" if profile_calls["count"] == 1 else "曹守岭（已更新）",
                        "email": "cao@example.com",
                        "avatar_url": "/uploads/avatars/demo.png",
                        "tenant_id": "tenant-1",
                        "tenant_name": "启元研发部",
                    },
                },
            )
        if url.endswith("/api/v1/health"):
            return httpx.Response(200, json={"status": "ok"})
        if url.endswith("/api/model-gateway/v1/models"):
            return httpx.Response(401, json={"detail": "audience mismatch"})
        return httpx.Response(404)

    store = GenesisSessionStore()
    service = GenesisAuthService(store=store, http_client_factory=_make_mock_client_factory(handler))
    started = service.start_login(request_origin="http://127.0.0.1:5173")
    params = {k: v[0] for k, v in parse_qs(urlparse(started["authorize_url"]).query).items()}
    nonce_holder.append(params["nonce"])

    ok, record, err = service.complete_callback({"code": "code-1", "state": params["state"]})
    assert ok is True
    assert err is None
    assert record is not None
    assert record.user.display_name == "曹守岭"
    assert record.user.username == "caoshouling"
    assert record.user.tenant_name == "启元研发部"
    assert record.user.avatar_url == "http://127.0.0.1:8200/uploads/avatars/demo.png"
    assert record.refresh_token == ""

    # Clicking refresh while access_token is still valid must NOT clear session; it refreshes profile in place.
    refreshed = service.refresh_session(force=True)
    assert refreshed.user.display_name == "曹守岭（已更新）"
    assert refreshed.platform_connected is True
    assert store.load() is not None
