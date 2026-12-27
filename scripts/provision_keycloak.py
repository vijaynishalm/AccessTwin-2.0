"""Provision the AccessTwin demo realm using the Keycloak Admin REST API."""
import argparse
import getpass
import http.client
import json
import sys
import warnings
from urllib.parse import urlencode

REALM = "/admin/realms/accesstwin-demo-tech"
MARK = "AccessTwin Task 007"
PEOPLE = {
    "Engineering": ("Mira Patel", "Jon Bell"),
    "Finance": ("Lina Chen", "Dev Rao"),
    "HR": ("Nora Reed", "Sam Diaz"),
    "IT": ("Asha Bose", "Leo Park"),
}
APPS = {
    "at-builds": ("build-read", "build-submit"),
    "at-metrics": ("metrics-read", "metrics-write"),
}
BOTS = {"ci-bot": ("at-builds", "build-submit"),
        "monitor-bot": ("at-metrics", "metrics-read")}


class Failure(Exception):
    pass


class Admin:
    def __init__(self):
        self.token = None

    def request(self, method, path, data=None):
        headers = {}
        if self.token is None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            body = urlencode(data)
        else:
            headers["Authorization"] = "Bearer " + self.token
            headers["Content-Type"] = "application/json"
            body = json.dumps(data) if data is not None else None
            path = REALM + path
        conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=15)
        action = method + " " + path.split("?")[0]
        try:
            conn.request(method, path, body, headers)
            response = conn.getresponse()
            if not 200 <= response.status < 300:
                raise Failure(f"{action} returned HTTP {response.status}")
            raw = response.read()
            return json.loads(raw) if raw else None
        except (OSError, http.client.HTTPException, ValueError):
            raise Failure(f"{action} failed. Check connectivity and response format.") from None
        finally:
            conn.close()

    def login(self):
        if not sys.stdin.isatty():
            raise Failure("Run from an interactive terminal.")
        username = input("Master realm admin username: ").strip()
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("Admin password: ")
        if not username or not password:
            raise Failure("Both credentials are required.")
        result = self.request("POST", "/realms/master/protocol/openid-connect/token",
                              dict(client_id="admin-cli", grant_type="password",
                                   username=username, password=password))
        self.token = result["access_token"]
        if not self.token:
            raise Failure("Missing access token.")


class Provision:
    def __init__(self, request, dry=False):
        self.request = request
        self.dry = dry
        self.changes = 0

    def change(self, method, path, data, label):
        print("Would" if self.dry else "Will", label)
        self.changes += 1
        if not self.dry:
            self.request(method, path, data)

    def ensure(self, path, field, name, **attrs):
        def lookup():
            if path == "/clients":
                query = {"clientId": name}
            elif path == "/users":
                query = {"username": name, "exact": "true"}
            else:
                query = {"search": name, "max": 1000}
                if path == "/groups":
                    query.update(exact="true", populateHierarchy="false")
            rows = self.request("GET", path + "?" + urlencode(query))
            matches = [r for r in rows if r[field] == name]
            if len(matches) > 1:
                raise Failure(f"Ambiguous match for {name}")
            return matches[0] if matches else None

        obj = lookup() if path else None
        if obj is None:
            data = {field: name, **attrs}
            self.change("POST", path, data, "create " + name)
            if self.dry:
                return dict(data, id=None)
            obj = lookup()
            if not obj:
                raise Failure(f"Cannot find newly created {name}")
        if path == "/groups" and obj["path"] != "/" + name:
            raise Failure(f"Expected top-level group {name}")
        if path == "/clients":
            obj = self.request("GET", "/clients/" + obj["id"])
        if any(obj.get(k) != v for k, v in attrs.items()):
            raise Failure(f"Conflicting configuration for {name}. Review before retrying.")
        if obj.get("composite"):
            raise Failure(f"Unexpected composite role {name}")
        return obj

    def grant(self, path, role, label, exclusive=False):
        current = self.request("GET", path) if path else []
        if exclusive and any(r["id"] != role["id"] for r in current):
            raise Failure(f"Unexpected grants for {label}")
        if not any(r["id"] == role["id"] for r in current):
            self.change("POST", path, [role], "grant " + role["name"] + " to " + label)

    def client(self, name, bot):
        return self.ensure("/clients", "clientId", name, description=MARK,
                           enabled=True, protocol="openid-connect", publicClient=False,
                           bearerOnly=not bot, serviceAccountsEnabled=bot,
                           standardFlowEnabled=False, implicitFlowEnabled=False,
                           directAccessGrantsEnabled=False, fullScopeAllowed=False)["id"]

    def run(self):
        resources = {}
        for app, names in APPS.items():
            cid = self.client(app, False)
            for name in names:
                role = self.ensure(cid and f"/clients/{cid}/roles", "name", name)
                resources[app, name] = cid, role

        for department, staff in PEOPLE.items():
            group = self.ensure("/groups", "name", department)
            for person, level in zip(staff, ("employee", "manager"), strict=True):
                name = department.lower() + "-" + level
                role = self.ensure("/roles", "name", name)
                first, last = person.split()
                login = first.lower() + "." + last.lower()
                uid = self.ensure("/users", "username", login, enabled=True,
                                  firstName=first, lastName=last,
                                  email=login + "@example.invalid")["id"]
                base = uid and "/users/" + uid
                groups = self.request("GET", base + "/groups?max=1000") if uid else []
                if not any(g["id"] == group["id"] for g in groups):
                    self.change("PUT", base and group["id"] and base + "/groups/" + group["id"],
                                None, f"add {login} to {department}")
                self.grant(base and base + "/role-mappings/realm", role, login)

        for bot, resource in BOTS.items():
            cid, role = resources[resource]
            bid = self.client(bot, True)
            base = bid and "/clients/" + bid
            uid = self.request("GET", base + "/service-account-user")["id"] if bid else None
            self.grant(uid and cid and f"/users/{uid}/role-mappings/clients/{cid}",
                       role, bot, exclusive=True)
            self.grant(base and cid and base + "/scope-mappings/clients/" + cid,
                       role, bot + " token scope", exclusive=True)
        print("Planned changes:" if self.dry else "Applied changes:", self.changes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Authenticate and preview changes")
    args = parser.parse_args()
    try:
        admin = Admin()
        admin.login()
        Provision(admin.request, args.dry_run).run()
    except Failure as exc:
        sys.exit(f"Error: {exc}")
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        sys.exit("Secure input unavailable or interrupted.")
    except Exception:
        sys.exit("Unexpected error. Check the Keycloak API and realm configuration.")


if __name__ == "__main__":
    main()
