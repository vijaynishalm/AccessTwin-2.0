"""Manual Keycloak PKCE smoke test. Run directly with Python 3.12."""
import asyncio
import base64
import hashlib
import http.client
import json
import secrets
import sys
import webbrowser
from urllib.parse import parse_qs, urlencode

ISSUER = "http://localhost:8080/realms/accesstwin-demo-tech/protocol/openid-connect"
CLIENT = "accesstwin-frontend"
CALLBACK = "/auth/callback"
REDIRECT = "http://localhost:5173" + CALLBACK
ME = "/api/v1/auth/me"


def authorization_url(verifier, state):
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return ISSUER + "/auth?" + urlencode({
        "client_id": CLIENT,
        "redirect_uri": REDIRECT,
        "response_type": "code",
        "response_mode": "form_post",
        "scope": "openid",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })


async def read_callback(reader, state):
    # Accept only the bounded, fixed-length form sent by the browser.
    headers = (await reader.readuntil(b"\r\n\r\n")).decode("ascii").split("\r\n")
    if headers[0] != f"POST {CALLBACK} HTTP/1.1":
        raise ValueError
    fields = {}
    for line in headers[1:-2]:
        name, sep, value = line.partition(":")
        name = name.lower()
        if not sep or name in fields:
            raise ValueError
        fields[name] = value.strip()
    if (fields.get("host") != "localhost:5173"
            or "transfer-encoding" in fields
            or fields.get("content-type", "").split(";")[0] != "application/x-www-form-urlencoded"):
        raise ValueError
    size = int(fields["content-length"])
    if not 0 < size <= 16384:
        raise ValueError
    body = await reader.readexactly(size)
    form = parse_qs(body.decode("ascii"), keep_blank_values=True,
                    strict_parsing=True, max_num_fields=16)
    states = form.get("state", [])
    if len(states) != 1 or not secrets.compare_digest(states[0], state):
        raise ValueError
    if "error" in form:
        return None
    codes = form.get("code", [])
    if len(codes) != 1 or not codes[0]:
        raise ValueError
    return codes[0]


async def login(verifier):
    state = secrets.token_urlsafe(32)
    result = asyncio.get_running_loop().create_future()

    async def handle(reader, writer):
        try:
            try:
                code = await asyncio.wait_for(read_callback(reader, state), 5)
                if result.done():
                    raise ValueError
                result.set_result(code)
                status = b"200 OK"
            except Exception:
                status = b"400 Bad Request"
            writer.write(b"HTTP/1.1 " + status + b"\r\nConnection: close\r\n"
                         b"Cache-Control: no-store\r\nReferrer-Policy: no-referrer\r\n"
                         b"Content-Type: text/plain\r\n\r\nCheck the terminal for results.")
            await asyncio.wait_for(writer.drain(), 2)
        except Exception:
            pass  # Never log a request or a client disconnect.
        finally:
            writer.close()

    async with await asyncio.start_server(handle, "127.0.0.1", 5173, limit=16384):
        if not webbrowser.open(authorization_url(verifier, state)):
            raise RuntimeError
        return await asyncio.wait_for(result, 180)


def exchange(code, verifier):
    body = urlencode({"grant_type": "authorization_code", "client_id": CLIENT,
                      "redirect_uri": REDIRECT, "code": code, "code_verifier": verifier})
    # HTTPConnection makes one direct request without proxy, netrc or redirect handling.
    conn = http.client.HTTPConnection("localhost", 8080, timeout=10)
    try:
        conn.request("POST", ISSUER.split(":8080", 1)[1] + "/token", body,
                     {"Content-Type": "application/x-www-form-urlencoded"})
        with conn.getresponse() as response:
            print(f"Token exchange HTTP {response.status}")
            if response.status != 200:
                raise ValueError
            data = json.loads(response.read(131073))
            tokens = data["access_token"], data["id_token"]
            if not all(isinstance(t, str) and t and t.isascii() and t.isprintable()
                       and " " not in t for t in tokens):
                raise ValueError
            return tokens
    finally:
        conn.close()


def check(token):
    conn = http.client.HTTPConnection("127.0.0.1", 8000, timeout=10)
    try:
        headers = {} if token is None else {"Authorization": "Bearer " + token}
        conn.request("GET", ME, headers=headers)
        with conn.getresponse() as response:
            return response.status
    finally:
        conn.close()


def main():
    stage = "Browser login or callback"
    try:
        verifier = secrets.token_urlsafe(64)
        code = asyncio.run(login(verifier))
        if not code:
            raise ValueError
        stage = "Token exchange"
        access, identity = exchange(code, verifier)
        passed = True
        for label, token, expected in (("Access token", access, 200),
                                       ("ID token", identity, 401),
                                       ("Missing token", None, 401)):
            try:
                status = check(token)
                ok = status == expected
                print(f"{label} HTTP {status} {'PASS' if ok else 'FAIL'}")
                passed &= ok
            except Exception:
                print(f"{label} FAIL")
                passed = False
        return 0 if passed else 1
    except (Exception, KeyboardInterrupt):
        print(f"{stage} FAIL")
        return 1


if __name__ == "__main__":
    sys.exit(main())
