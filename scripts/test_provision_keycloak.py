"""Offline tests. Run via unittest discovery with scripts as the start directory."""
import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import provision_keycloak as kc


class FakeRealm:
    def __init__(self):
        self.rows = {}
        self.writes = []
        self.counter = 0

    def __call__(self, method, url, data=None):
        path = url.split("?")[0]
        if method == "GET":
            if path.endswith("/service-account-user"):
                return {"id": "service-" + path.split("/")[2]}
            if path.startswith("/clients/") and path.count("/") == 2:
                return next(c for c in self.rows["/clients"] if path == "/clients/" + c["id"])
            return self.rows.get(path, [])
        self.writes.append((method, path, data))
        if method == "PUT":
            parent, gid = path.rsplit("/", 1)
            self.rows.setdefault(parent, []).append({"id": gid})
        elif isinstance(data, list):
            self.rows.setdefault(path, []).extend(data)
        else:
            self.counter += 1
            row = dict(data, id=str(self.counter))
            if path == "/groups":
                row["path"] = "/" + row["name"]
            self.rows.setdefault(path, []).append(row)


class Tests(unittest.TestCase):
    def setUp(self):
        self.api = FakeRealm()
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(patch("http.client.HTTPConnection", side_effect=AssertionError))

    def provision(self, dry=False):
        job = kc.Provision(self.api, dry)
        job.run()
        return job.changes

    def test_preview_and_repeat(self):
        count = self.provision(True)
        self.assertFalse(self.api.writes)
        self.assertEqual(count, self.provision())
        self.assertEqual(count, len(self.api.writes))
        self.api.writes.clear()
        self.assertEqual(self.provision(), 0)
        self.assertEqual(self.provision(True), 0)
        self.assertFalse(self.api.writes)

    def test_staff(self):
        self.provision()
        rows = self.api.rows
        self.assertEqual(len(rows["/users"]), 8)
        self.assertEqual(len(rows["/roles"]), 8)
        self.assertEqual(len(rows["/groups"]), 4)
        for group in rows["/groups"]:
            levels = []
            for user in rows["/users"]:
                self.assertNotIn("credentials", user)
                base = "/users/" + user["id"]
                if rows[base + "/groups"] == [{"id": group["id"]}]:
                    levels.append(rows[base + "/role-mappings/realm"][0]["name"])
            self.assertCountEqual(levels, [group["name"].lower() + "-" + l
                                           for l in ("employee", "manager")])

    def test_bot_scopes(self):
        self.provision()
        rows = self.api.rows
        clients = {c["clientId"]: c for c in rows["/clients"]}
        self.assertEqual(len(clients), 4)
        for bot, (app, name) in kc.BOTS.items():
            self.assertTrue(clients[bot]["serviceAccountsEnabled"])
            self.assertFalse(clients[bot]["fullScopeAllowed"])
            self.assertNotIn("secret", clients[bot])
            bid, cid = clients[bot]["id"], clients[app]["id"]
            grants = rows[f"/users/service-{bid}/role-mappings/clients/{cid}"]
            self.assertEqual([r["name"] for r in grants], [name])
            self.assertEqual(grants, rows[f"/clients/{bid}/scope-mappings/clients/{cid}"])
            self.assertIn(grants[0], rows[f"/clients/{cid}/roles"])
        self.assertFalse(any("master" in path for _, path, _ in self.api.writes))

    def test_repair_and_conflict(self):
        self.provision()
        rows = self.api.rows
        rows["/users/" + rows["/users"][0]["id"] + "/groups"].clear()
        self.assertEqual(self.provision(), 1)
        rows["/clients"][0]["description"] = "unrelated"
        with self.assertRaises(kc.Failure):
            self.provision()

    def test_http_error_does_not_echo_body(self):
        with patch("http.client.HTTPConnection") as connection:
            response = connection.return_value.getresponse.return_value
            response.status = 403
            admin = kc.Admin()
            admin.token = str(id(admin))
            with self.assertRaisesRegex(kc.Failure, "HTTP 403"):
                admin.request("GET", "/users")
            response.read.assert_not_called()
            self.assertEqual(connection.return_value.request.call_args.args[1],
                             "/admin/realms/accesstwin-demo-tech/users")
