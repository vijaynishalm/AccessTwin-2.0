import json
import time

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.main import create_app
from app.modules.authentication import verifier

ISS = "http://localhost:8080/realms/accesstwin-demo-tech"
CERTS = ISS + "/protocol/openid-connect/certs"
PATH = "/api/v1/auth/me"


@pytest.fixture(scope="module")
def keys():
    return [rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2)]


@pytest.fixture
def provider(monkeypatch, keys):
    state = {"calls": [], "time": 100, "index": 0, "uri": CERTS}

    def handle(request):
        url = str(request.url)
        state["calls"].append(url)
        assert "authorization" not in request.headers
        if url == ISS + "/.well-known/openid-configuration":
            return httpx.Response(200, json={"issuer": ISS, "jwks_uri": state["uri"]})
        assert url == CERTS
        if state.get("failure"):
            raise httpx.ReadTimeout("private-upstream-marker")
        if "bad_keys" in state:
            return httpx.Response(200, json={"keys": state["bad_keys"]})
        i = state["index"]
        jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(keys[i].public_key()))
        return httpx.Response(200, json={"keys": [dict(jwk, kid=str(i), alg="RS256")]})

    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(
        transport=httpx.MockTransport(handle), **kw
    ))
    monkeypatch.setattr(verifier, "monotonic", lambda: state["time"])
    monkeypatch.delenv("ACCESSTWIN_DB_PASSWORD", raising=False)
    for name in verifier.AuthSettings.model_fields:
        monkeypatch.delenv("ACCESSTWIN_AUTH_" + name.upper(), raising=False)
    return state


@pytest.fixture
def client(provider):
    with TestClient(create_app()) as session:
        yield session


def signed(keys, index=0, **changes):
    now = int(time.time())
    claims = dict(iss=ISS, aud=["account", "accesstwin-api"], sub="alice", typ="Bearer",
                  iat=now-60, exp=now+60, email="private-identity-marker")
    claims.update(changes)
    return jwt.encode({k: v for k, v in claims.items() if v is not None},
                      keys[index], algorithm="RS256", headers={"kid": str(index)})


def call(client, token):
    return client.get(PATH, headers={"Authorization": "Bearer " + token})


def test_identity_and_confidentiality(client, keys, capsys, caplog):
    token = signed(keys)
    response = call(client, token)
    assert response.json() == {"iss": ISS, "sub": "alice"}
    assert response.headers["cache-control"] == "no-store"
    rejected = call(client, token + "bad")
    assert rejected.status_code == 401
    output = capsys.readouterr().err + caplog.text + response.text + rejected.text
    assert all(value not in output for value in [token, "private-identity-marker"])


@pytest.mark.parametrize("changes", [
    {"exp": 1}, {"nbf": 4102444800}, {"aud": "frontend"}, {"iss": "https://invalid.invalid"},
    {"typ": "ID"}, {"typ": None}, {"sub": None}, {"sub": " "}, {"exp": None},
    {"iat": None}, {"aud": None}, {"iss": None},
])
def test_bad_claims(client, keys, changes, provider):
    response = call(client, signed(keys, **changes))
    assert response.status_code == 401
    assert response.json() == {"detail": "Unauthorized"}
    if "iss" in changes:
        assert not provider["calls"]


def test_missing_unsigned_and_bad_algorithm(client, provider):
    response = client.get(PATH)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    for alg, key in [("none", None), ("HS256", b"x"*32)]:
        assert call(client, jwt.encode({"iss": ISS}, key, algorithm=alg,
                                       headers={"kid": "0"})).status_code == 401
    assert not provider["calls"]


def test_tampered(client, keys):
    parts = signed(keys).split(".")
    parts[1] = signed(keys, sub="mallory").split(".")[1]
    assert call(client, ".".join(parts)).status_code == 401


def test_rotation(client, keys, provider):
    assert call(client, signed(keys)).status_code == 200
    provider["index"] = 1
    assert call(client, signed(keys, 1)).status_code == 401
    assert len(provider["calls"]) == 2
    provider["time"] += 11
    assert call(client, signed(keys, 1)).status_code == 200
    assert call(client, signed(keys)).status_code == 401
    assert len(provider["calls"]) == 4


def test_expired_cache_timeout(client, keys, provider, caplog, capsys):
    token = signed(keys)
    assert call(client, token).status_code == 200
    provider.update(time=401, failure=True)
    for _ in range(2):
        response = call(client, token)
        assert response.status_code == 503
        assert response.json() == {"detail": "Authentication unavailable"}
    assert len(provider["calls"]) == 4
    assert "private-upstream-marker" not in caplog.text + capsys.readouterr().err
    provider.update(time=412, failure=False)
    assert call(client, token).status_code == 200


def test_untrusted_discovery(client, keys, provider):
    provider["uri"] = "https://invalid.invalid/keys"
    assert call(client, signed(keys)).status_code == 503
    assert len(provider["calls"]) == 1


@pytest.mark.parametrize("entries", [[], None, [{"kid": "0", "kty": "RSA", "n": 1}]])
def test_invalid_keys(client, keys, provider, entries):
    provider["bad_keys"] = entries
    assert call(client, signed(keys)).status_code == 503


def test_key_url_header_rejected(client, keys, provider):
    token = jwt.encode({"iss": ISS}, keys[0], algorithm="RS256",
                       headers={"kid": "0", "jku": "https://invalid.invalid/keys"})
    assert call(client, token).status_code == 401
    assert not provider["calls"]
