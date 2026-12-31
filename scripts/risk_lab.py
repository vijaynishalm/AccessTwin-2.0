"""Task 023A. Local Docker lifecycle and guarded Keycloak transport."""
import argparse
import ctypes
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
from types import ModuleType, SimpleNamespace
from urllib.parse import urlencode
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))
from risk_lab_analysis import demonstrate, require, LAB, API, USER, ADMIN, AUDITOR
from app.modules.identities import connector

IMAGE = "quay.io/keycloak/keycloak:26.8.4"
HOST, PORT = "127.0.0.1", 18080
ORIGIN = f"http://{HOST}:{PORT}"
NAME = "accesstwin-task023-"
LABEL = "accesstwin.task023.run"
BASE = "/admin/realms/" + LAB
LOGIN = "/realms/master/protocol/openid-connect/token"
DISCOVERY = "/realms/master/.well-known/openid-configuration"
OIDC = f"/realms/{LAB}/protocol/openid-connect"
BIND = {"8080/tcp": [{"HostIp": HOST, "HostPort": str(PORT)}]}
MIB = 1024 ** 2


def docker(*args):
    return subprocess.run(["docker", *args], check=True, timeout=30, text=True,
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE).stdout.strip()


def local_image():
    require(not any(os.environ.get(k) for k in ("DOCKER_HOST", "DOCKER_CONTEXT")),
            "Remove Docker endpoint overrides first")
    endpoint = docker("context", "inspect", "--format", "{{.Endpoints.docker.Host}}")
    require(endpoint.startswith(("npipe:////./pipe/", "unix:///")), "Local Docker required")
    image = docker("image", "inspect", IMAGE, "--format", "{{.Id}}")
    require(re.fullmatch("sha256:[0-9a-f]{64}", image), "Cached image unavailable")
    return image


def available_ram():
    if os.name == "nt":
        class Memory(ctypes.Structure):
            _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32),
                        ("total", ctypes.c_uint64), ("available", ctypes.c_uint64),
                        ("rest", ctypes.c_uint64 * 5)]
        info = Memory()
        info.length = ctypes.sizeof(info)
        require(ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(info)), "RAM check")
        return info.available
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024
    raise RuntimeError("RAM unavailable")


def preflight():
    ram, disk = available_ram() // MIB, shutil.disk_usage(ROOT).free // MIB
    print(f"Host available RAM {ram} MiB, workspace disk free {disk} MiB")
    require(ram >= 2048 and disk >= 500, "Insufficient host capacity")
    with socket.socket() as sock:
        if os.name == "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind((HOST, PORT))
    image = local_image()
    require(int(docker("info", "--format", "{{.MemTotal}}")) >= 2048 * MIB, "Docker RAM")
    print("Loopback port available, cached image", image)
    return image


# Only selected non-sensitive fields cross the Docker inspection boundary.
FIELDS = ("Id", "Name", "Image", "Config.Labels", "HostConfig.PortBindings",
          "HostConfig.NetworkMode", "HostConfig.Binds", "HostConfig.LogConfig.Type",
          "State.Running", "NetworkSettings.Ports", "HostConfig.Privileged")
FORMAT = " ".join("{{json ." + key + "}}" for key in FIELDS)
BOOT = ('IFS= read -r KC_BOOTSTRAP_ADMIN_PASSWORD || exit 1; '
        'export KC_BOOTSTRAP_ADMIN_PASSWORD; '
        'exec /opt/keycloak/bin/kc.sh start-dev --db=dev-mem --http-port=8080')


class Lab:
    def __init__(self, image, run):
        require(re.fullmatch("[a-f0-9]{32}", run), "Invalid run ID")
        self.image, self.run = image, run
        self.name = NAME + run
        self.cid = None

    def verify(self, running=True):
        raw = docker("container", "inspect", "--format", FORMAT, self.cid or self.name)
        decoder = json.JSONDecoder()
        fields = []
        for _ in FIELDS:
            value, end = decoder.raw_decode(raw)
            fields.append(value)
            raw = raw[end:].lstrip()
        cid, name, image, labels, ports, network, binds, log, live, actual, privileged = fields
        require(re.fullmatch("[a-f0-9]{64}", cid) and cid == (self.cid or cid)
                and name == "/" + self.name and image == self.image
                and labels.get(LABEL) == self.run and ports == BIND and network == "bridge"
                and not binds and log == "none" and not privileged, "A20 ownership")
        if running:
            require(live and {k: v for k, v in actual.items() if v} == BIND, "A02 binding")
        return cid

    def create(self):
        self.cid = docker("create", "--pull=never", "--name", self.name, "--label",
                          LABEL + "=" + self.run, "--network", "bridge", "--publish",
                          f"{HOST}:{PORT}:8080", "--memory", "1536m", "--memory-swap",
                          "1536m", "--log-driver", "none", "--ulimit", "core=0:0",
                          "--tmpfs", "/opt/keycloak/data:rw,size=128m,mode=1777",
                          "--tmpfs", "/tmp:rw,size=128m,mode=1777",
                          "-i", "--env", "KC_BOOTSTRAP_ADMIN_USERNAME=lab-bootstrap",
                          "--entrypoint", "/bin/bash", self.image, "-c", BOOT)

    def start(self, password):
        self.verify(False)
        proc = subprocess.Popen(["docker", "start", "-ai", self.cid], stdin=subprocess.PIPE,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        proc.stdin.write(password.encode("ascii") + b"\n")
        proc.stdin.close()
        return proc

    def cleanup(self):
        cid = self.verify(False)
        docker("rm", "--force", cid)
        print("Removed lab container", self.name)

    def connection(self, host, port, timeout):
        require((host, port) == ("127.0.0.1", 18080), "A02 origin")
        self.verify()
        return http.client.HTTPConnection(host, port, timeout=timeout)

    def request(self, method, path, token=None, body=None):
        check_route(method, path)
        headers = {"Accept": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        if body is not None:
            form = path == LOGIN
            headers["Content-Type"] = ("application/x-www-form-urlencoded" if form
                                       else "application/json")
            body = urlencode(body) if form else json.dumps(body)
        conn = self.connection(HOST, PORT, 10)
        try:
            conn.request(method, path, body, headers)
            with conn.getresponse() as response:
                require(response.status in (200, 201, 204), f"Lab HTTP {response.status}")
                if response.status == 200:
                    return json.loads(response.read(8388608))
        finally:
            conn.close()

    def ready(self, proc):
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            require(proc.poll() is None, "Lab exited")
            time.sleep(2)
            try:
                if docker("inspect", "--format", "{{.State.Running}}", self.cid) != "true":
                    continue
                data = self.request("GET", DISCOVERY)
            except (OSError, http.client.HTTPException):
                continue
            require(data["issuer"] == ORIGIN + "/realms/master", "A20 issuer")
            return
        raise RuntimeError("Readiness timeout")


def check_route(method, path):
    require((method, path) in {("GET", DISCOVERY), ("POST", LOGIN), ("POST", "/admin/realms")}
            or (method == "GET" and path == BASE + "/users?exact=true&username=alex.reviewer")
            or (method in ("GET", "POST", "PUT") and path.startswith(BASE + "/")
                and re.fullmatch(r"[a-zA-Z0-9_/?=&-]+", path)), "A01 route")


def make_collector(lab, secret):
    # Execute the trusted repository module in a private namespace, never edit the import.
    file = ROOT / "backend/app/modules/identities/connector.py"
    source = file.read_text(encoding="utf-8")
    for old, new in [('REALM = "accesstwin-demo-tech"', f'REALM = "{LAB}"'),
                     ('"127.0.0.1", 8080,', '"127.0.0.1", 18080,'),
                     ('{host}:8080/realms/', '{host}:18080/realms/')]:
        require(source.count(old) == 1, "Collector contract changed")
        source = source.replace(old, new)
    module = ModuleType("lab_connector")
    exec(compile(source, str(file), "exec"), vars(module))
    module.http = SimpleNamespace(client=SimpleNamespace(HTTPConnection=lab.connection))
    require(module.REALM == LAB and module.OIDC == OIDC and module.CLIENT == "accesstwin-sync",
            "A01 collector")

    class ScopedCollector(module.Keycloak):
        def _request(self, path, form=None):
            route = path.split("?")[0]
            require((form is not None and path == OIDC + "/token") or
                    (form is None and (path == OIDC + "/certs" or
                     (route.startswith(BASE + "/") and module.RESOURCE.fullmatch(route[len(BASE):])))),
                    "A01 collector route")
            return super()._request(path, form)

    return ScopedCollector(secret)

def provision(lab, password):
    def login():
        return lab.request("POST", LOGIN, body=dict(client_id="admin-cli", grant_type="password",
                           username="lab-bootstrap", password=password))["access_token"]

    token = login()
    lab.request("POST", "/admin/realms", token, dict(realm=LAB, enabled=True,
                registrationAllowed=False, resetPasswordAllowed=False))

    def call(path, body=None, method=None):
        return lab.request(method or ("GET" if body is None else "POST"), BASE + path, token, body)

    def find(name):
        row, = call("/clients?clientId=" + name)
        require(row["clientId"] == name, "Client lookup")
        return str(UUID(row["id"]))

    def roles(client, names):
        result = [call(f"/clients/{client}/roles/{name}") for name in sorted(names)]
        require({r["name"] for r in result} == set(names)
                and all(r["containerId"] == client for r in result), "Role lookup")
        return result

    settings = dict(protocol="openid-connect", enabled=True, standardFlowEnabled=False,
                    implicitFlowEnabled=False, directAccessGrantsEnabled=False,
                    fullScopeAllowed=False, authorizationServicesEnabled=False)
    call("/clients", dict(settings, clientId=API, publicClient=True, serviceAccountsEnabled=False))
    api = find(API)
    for name in (ADMIN, AUDITOR):
        call(f"/clients/{api}/roles", dict(name=name, composite=False))
    call("/users", dict(username=USER, enabled=True))
    alex, = call("/users?exact=true&username=" + USER)
    require(alex["username"] == USER and alex["enabled"], "A03 user")
    uid = str(UUID(alex["id"]))
    call(f"/users/{uid}/role-mappings/clients/{api}", roles(api, [ADMIN, AUDITOR]))

    token = login()
    secret = secrets.token_urlsafe(40)
    call("/clients", dict(settings, clientId=connector.CLIENT, secret=secret, publicClient=False,
                          clientAuthenticatorType="client-secret", serviceAccountsEnabled=True,
                          defaultClientScopes=["roles", "kc-admin-api"], optionalClientScopes=[]))
    sync, management = find(connector.CLIENT), find("realm-management")
    scopes = {row["name"]: row["id"] for row in call("/client-scopes")}
    existing = {r["name"] for r in call(f"/clients/{sync}/default-client-scopes")}
    for name in sorted({"roles", "kc-admin-api"} - existing):
        call(f"/clients/{sync}/default-client-scopes/{scopes[name]}", method="PUT")
    assigned = call(f"/clients/{sync}/default-client-scopes")
    require({"roles", "kc-admin-api"} <= {r["name"] for r in assigned}, "Collector scopes")
    account = str(UUID(call(f"/clients/{sync}/service-account-user")["id"]))
    grants = roles(management, connector.REQUIRED)
    call(f"/users/{account}/role-mappings/clients/{management}", grants)
    call(f"/clients/{sync}/scope-mappings/clients/{management}", grants)
    return make_collector(lab, secret), uid


def isolation(event, args):
    # Process-local backstop, including indirect network attempts from dependencies.
    if event == "socket.connect":
        require(args[1] == ("127.0.0.1", 18080), "A20 socket")
    if event == "sqlite3.connect":
        require(args[0] == ":memory:", "A20 SQLite")
    if event == "import":
        require(not args[0].startswith(("sklearn", "app.modules.ml_", "app.modules.risk_analysis.hybrid")),
                "A19 ML")


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--run", action="store_true")
    mode.add_argument("--cleanup", metavar="RUN_ID")
    args = parser.parse_args()
    if args.cleanup is not None:
        Lab(local_image(), args.cleanup).cleanup()
        return
    image = preflight()
    if args.check:
        return
    sys.addaudithook(isolation)
    lab = Lab(image, uuid4().hex)
    print("Lab run ID", lab.run, flush=True)
    proc = None
    try:
        print("Creating disposable container", flush=True)
        lab.create()
        password = secrets.token_urlsafe(40)
        proc = lab.start(password)
        lab.ready(proc)
        print("Provisioning lab realm", flush=True)
        collector, uid = provision(lab, password)
        del password
        print("Collecting real Keycloak inventory and checking snapshot", flush=True)
        report = demonstrate(collector, uid)
        lab.verify()
        print(json.dumps(report, indent=2))
        print("A01-A20 passed, including undeclared-access rejection")
    finally:
        if lab.cid:
            lab.cleanup()
        if proc:
            proc.wait(timeout=20)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Never emit HTTP payloads, command arguments, local variables or tracebacks.
        from risk_lab_analysis import LabFailure
        print("Lab stopped:", str(error) if isinstance(error, LabFailure) else type(error).__name__,
              file=sys.stderr)
        sys.exit(1)
