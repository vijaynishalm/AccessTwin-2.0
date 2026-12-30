"""Fixed loopback origin, no proxy, redirect, cookie jar or HTTP request logging."""
import http.client
import json
import re
import time
from urllib.parse import urlencode

import jwt

REALM = "accesstwin-demo-tech"
CLIENT = "accesstwin-sync"
REQUIRED = {"view-users", "view-clients", "view-realm"}
IMPLIED = {"query-users", "query-groups", "query-clients"}
OIDC = f"/realms/{REALM}/protocol/openid-connect"
RESOURCE = re.compile(
    r"/(?:users(?:/count|/[\w:-]+/(?:groups|role-mappings))?"
    r"|groups(?:/count|/[\w:-]+/(?:children|role-mappings))?"
    r"|clients(?:/[\w:-]+/(?:roles|service-account-user))?"
    r"|roles|roles-by-id/[\w:-]+/composites)", re.ASCII
)
PAGE = 100
LIMIT = 8 * 1024 * 1024


class SyncError(Exception):
    """Only constant messages or numeric HTTP status codes may cross this boundary."""


def require(condition):
    if not condition:
        raise SyncError("Invalid or incomplete inventory")


def identifier(row):
    value = row.get("id") if isinstance(row, dict) else None
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_:-]{1,255}", value))
    return value


class Keycloak:
    def __init__(self, secret):
        require(isinstance(secret, str) and 0 < len(secret) <= 4096)
        self._secret = secret
        self._token = None
        self.deadline = time.monotonic() + 1800

    def _request(self, path, form=None):
        headers = {"Accept": "application/json"}
        if path.startswith("/admin/"):
            headers["Authorization"] = "Bearer " + self._token
        elif form is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        for attempt in range(3):
            if time.monotonic() >= self.deadline:
                raise SyncError("Inventory time limit reached")
            conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=10)
            try:
                conn.request("GET" if form is None else "POST", path, form, headers)
                with conn.getresponse() as response:
                    status = response.status
                    if status == 200:
                        require(response.headers.get_content_type() == "application/json")
                        body = response.read(LIMIT + 1)
                        require(len(body) <= LIMIT)
                        require(response.length in (None, 0))
                        return status, json.loads(body)
                    if status not in (429, 502, 503, 504):
                        return status, None
            except (OSError, http.client.HTTPException):
                pass
            except (ValueError, RecursionError):
                raise SyncError("Invalid Keycloak response") from None
            finally:
                conn.close()
            if attempt < 2:
                time.sleep(0.5 * (2 ** attempt))
        raise SyncError("Keycloak unavailable")

    def _authenticate(self):
        form = urlencode({"grant_type": "client_credentials", "client_id": CLIENT,
                          "client_secret": self._secret})
        status, data = self._request(OIDC + "/token", form)
        if status != 200:
            raise SyncError(f"Client authentication HTTP {status}")
        token = data.get("access_token") if isinstance(data, dict) else None
        require(isinstance(token, str) and re.fullmatch(r"[A-Za-z0-9._~-]{1,65536}", token))
        status, keys = self._request(OIDC + "/certs")
        if status != 200:
            raise SyncError(f"Realm signing keys HTTP {status}")
        self._validate(token, keys)
        self._token = token

    @staticmethod
    def _validate(token, keys):
        try:
            kid = jwt.get_unverified_header(token)["kid"]
            public, = [k for k in keys["keys"] if k.get("kid") == kid]
            require(public.get("kty") == "RSA" and public.get("use") == "sig"
                    and public.get("alg") == "RS256" and "d" not in public)
            key = jwt.PyJWK(public, algorithm="RS256").key
            require(2048 <= key.key_size <= 8192)
            claims = jwt.decode(
                token, key, algorithms=["RS256"], audience="realm-management",
                issuer=[f"http://{host}:8080/realms/{REALM}" for host in ("localhost", "127.0.0.1")],
                options={"require": ["exp", "iat", "sub", "iss", "aud"]},
            )
            roles = set(claims["resource_access"]["realm-management"]["roles"])
            require(claims["azp"] == CLIENT and claims["typ"] == "Bearer"
                    and REQUIRED <= roles <= REQUIRED | IMPLIED)
        except Exception:
            raise SyncError("Check service token issuer, audience and read-only grants") from None

    def get(self, path, **query):
        if not RESOURCE.fullmatch(path):
            raise SyncError("Invalid resource path")
        url = f"/admin/realms/{REALM}" + path
        if query:
            url += "?" + urlencode(query)
        if self._token is None:
            self._authenticate()
        status, data = self._request(url)
        if status == 401:
            self._authenticate()
            status, data = self._request(url)
        if status != 200:
            raise SyncError(f"Inventory read HTTP {status}")
        return data

    def pages(self, path, **query):
        seen = set()
        while True:
            rows = self.get(path, first=len(seen), max=PAGE, **query)
            require(isinstance(rows, list) and len(rows) <= PAGE)
            if not rows:
                return
            for row in rows:
                key = identifier(row)
                require(key not in seen and len(seen) < 100000)
                seen.add(key)
                yield row
