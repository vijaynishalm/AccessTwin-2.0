"""Keycloak access tokens. Each configured issuer owns a separate key cache."""
import json
from time import monotonic
from typing import Annotated, Any

import anyio
import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from pydantic import BaseModel, Field, StringConstraints, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .policy import Role, application_roles

Realm = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$")]


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ACCESSTWIN_AUTH_", env_file=None, frozen=True, hide_input_in_errors=True
    )
    base_url: str = Field(
        default="http://localhost:8080",
        pattern=r"^(http://(localhost|127\.0\.0\.1)|https://[a-zA-Z0-9.-]+)(:[0-9]{1,5})?$",
    )
    realms: tuple[Realm, ...] = Field(default=("accesstwin-demo-tech",), min_length=1, max_length=32)
    platform_realm: Realm | None = None
    audience: Realm = "accesstwin-api"
    ttl_seconds: int = Field(default=300, ge=30, le=3600)
    timeout_seconds: float = Field(default=3, gt=0, le=10)

    @model_validator(mode="after")
    def separate_authorities(self):
        if self.platform_realm in self.realms:
            raise ValueError("Platform and organization realms must be separate")
        return self


class Identity(BaseModel, frozen=True):
    roles: frozenset[Role] = Field(default_factory=frozenset, exclude=True)
    iss: str
    sub: str


class KeysUnavailable(Exception):
    pass


async def read_document(client: httpx.AsyncClient, url: str) -> dict:
    async with client.stream("GET", url) as response:
        response.raise_for_status()
        body = bytearray()
        async for chunk in response.aiter_bytes():
            body.extend(chunk)
            if len(body) > 262144:
                raise ValueError
    document = json.loads(body)
    if not isinstance(document, dict):
        raise ValueError
    return document


class RealmKeys:
    def __init__(self, issuer: str, settings: AuthSettings):
        self.issuer = issuer
        self.settings = settings
        self.lock = anyio.Lock()
        self.keys: dict[str, RSAPublicKey] = {}
        self.expires = self.retry_after = 0.0
        self.failed = False

    async def fetch(self) -> dict[str, RSAPublicKey]:
        certs = self.issuer + "/protocol/openid-connect/certs"
        async with httpx.AsyncClient(
            timeout=self.settings.timeout_seconds, trust_env=False, follow_redirects=False
        ) as client:
            metadata = await read_document(client, self.issuer + "/.well-known/openid-configuration")
            if metadata.get("issuer") != self.issuer or metadata.get("jwks_uri") != certs:
                raise ValueError
            entries = (await read_document(client, certs)).get("keys")
        if not isinstance(entries, list) or len(entries) > 64:
            raise ValueError
        keys = {}
        for item in entries:
            if not isinstance(item, dict):
                raise ValueError
            if (item.get("kty") != "RSA" or item.get("use", "sig") != "sig"
                    or item.get("alg", "RS256") != "RS256"):
                continue
            kid = item.get("kid")
            if not isinstance(kid, str) or not kid or kid in keys or "d" in item:
                raise ValueError
            if not all(isinstance(item.get(field), str) for field in ("n", "e")):
                raise ValueError
            key = jwt.PyJWK(item, algorithm="RS256").key
            if not isinstance(key, RSAPublicKey) or not 2048 <= key.key_size <= 8192:
                raise ValueError
            keys[kid] = key
        if not keys:
            raise ValueError
        return keys

    async def get(self, kid: str) -> RSAPublicKey:
        if monotonic() < self.expires and kid in self.keys:
            return self.keys[kid]
        async with self.lock:
            now = monotonic()
            if now >= self.retry_after and (now >= self.expires or kid not in self.keys):
                try:
                    with anyio.fail_after(self.settings.timeout_seconds):
                        self.keys = await self.fetch()
                except (TimeoutError, httpx.HTTPError, jwt.PyJWTError, ValueError,
                        TypeError, OverflowError, RecursionError, KeyError) as exc:
                    self.failed = True
                    raise KeysUnavailable from exc
                else:
                    self.failed = False
                    self.expires = monotonic() + self.settings.ttl_seconds
                finally:
                    self.retry_after = monotonic() + 10
            if monotonic() >= self.expires or (self.failed and kid not in self.keys):
                raise KeysUnavailable
            if kid not in self.keys:
                raise jwt.InvalidTokenError
            return self.keys[kid]


class Verifier:
    def __init__(self, settings: AuthSettings):
        self.audience = settings.audience
        self.realms = {}
        self.platform_issuer = None
        if settings.platform_realm:
            self.platform_issuer = f"{settings.base_url}/realms/{settings.platform_realm}"
            self.realms[self.platform_issuer] = RealmKeys(self.platform_issuer, settings)
        for realm in settings.realms:
            issuer = f"{settings.base_url}/realms/{realm}"
            self.realms[issuer] = RealmKeys(issuer, settings)

    async def verify(self, token: str) -> Identity:
        if len(token) > 16384:
            raise jwt.InvalidTokenError
        header = jwt.get_unverified_header(token)
        kid = header.get("kid")
        if (header.get("alg") != "RS256" or not isinstance(kid, str) or not kid.strip()
                or any(k in header for k in ("jku", "x5u", "jwk", "crit", "b64"))):
            raise jwt.InvalidTokenError
        # Unverified issuer only selects a preconfigured cache.
        issuer = jwt.decode(token, options={"verify_signature": False}).get("iss")
        if not isinstance(issuer, str) or issuer not in self.realms:
            raise jwt.InvalidTokenError
        key = await self.realms[issuer].get(kid)
        claims: dict[str, Any] = jwt.decode(
            token, key, algorithms=["RS256"], issuer=issuer, audience=self.audience,
            options={"require": ["iss", "sub", "aud", "exp", "iat", "typ"]},
        )
        if claims["typ"] != "Bearer" or not claims["sub"].strip():
            raise jwt.InvalidTokenError
        if any(type(claims[k]) is not int for k in ("iat", "exp", "nbf") if k in claims):
            raise jwt.InvalidTokenError
        return Identity(iss=issuer, sub=claims["sub"], roles=application_roles(claims))
