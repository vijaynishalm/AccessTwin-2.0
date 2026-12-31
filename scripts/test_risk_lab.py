"""Offline fixtures only. No Docker daemon, HTTP connection, secrets or live data."""
import json
import unittest
from unittest.mock import patch

import risk_lab as lab
import risk_lab_analysis as checks
from app.modules.identities import connector


class Inventory:
    """Minimal Admin REST shapes for the production collector."""
    def __init__(self, change_at=0):
        self.reads = 0
        self.change_at = change_at

    def pages(self, path, **query):
        if path == "/users":
            self.reads += 1
            return [dict(id="alex", enabled=True)]
        if path == "/clients":
            return [dict(id="api", clientId=checks.API, serviceAccountsEnabled=False),
                    dict(id="sync", clientId="accesstwin-sync", serviceAccountsEnabled=True)]
        if path == "/roles":
            return [dict(id="base", name="base", clientRole=False, composite=False)]
        if path == "/clients/api/roles":
            return [dict(id=name, name=name, containerId="api", clientRole=True, composite=False)
                    for name in (checks.ADMIN, checks.AUDITOR)]
        if path in ("/clients/sync/roles", "/groups", "/users/alex/groups", "/users/bot/groups"):
            return []
        raise AssertionError(path)

    def get(self, path, **query):
        if path == "/users/alex/role-mappings":
            roles = [dict(id=checks.AUDITOR)]
            if self.reads != self.change_at:
                roles.append(dict(id=checks.ADMIN))
            return {"clientMappings": {"api": {"id": "api", "mappings": roles}}}
        return {"/users/count": 1, "/groups/count": {"count": 0},
                "/clients/sync/service-account-user": dict(id="bot", enabled=True),
                "/users/bot/role-mappings": {}}[path]


class LabTests(unittest.TestCase):
    def setUp(self):
        self.lab = lab.Lab("image", "a"*32)
        self.lab.cid = "b"*64

    def test_offline_policy_and_sqlite_roundtrip(self):
        source = Inventory()
        report = checks.demonstrate(source, "alex")
        self.assertEqual(source.reads, 3)
        self.assertEqual(report["rule"], "R004")
        self.assertEqual(report["recommended_removal"], checks.ADMIN)
        self.assertEqual(report["safety"], "declared_access_preserved")
        self.assertEqual(report["removing_auditor"], "required_access_lost")
        self.assertEqual(report["undeclared_rejected"], 3)

    def test_inconsistent_collection_and_changed_assignments(self):
        for read, code in [(2, "A07"), (3, "A18")]:
            with self.subTest(read=read), self.assertRaisesRegex(checks.LabFailure, code):
                checks.demonstrate(Inventory(read), "alex")

    def test_missing_role_or_wrong_owner(self):
        graph = checks.collect(Inventory())
        graph[checks.m.Role][-1]["client_id"] = "sync"
        with self.assertRaisesRegex(checks.LabFailure, "A04"):
            checks.identify(graph, "alex")

    def test_isolated_connector_and_route_guards(self):
        api = lab.make_collector(self.lab, "fixture")
        self.assertEqual(connector.REALM, "accesstwin-demo-tech")
        with patch.object(self.lab, "verify", side_effect=checks.LabFailure("guard")) as verify:
            with self.assertRaisesRegex(checks.LabFailure, "guard"):
                api._request(lab.OIDC + "/certs")
            with self.assertRaisesRegex(checks.LabFailure, "guard"):
                self.lab.request("GET", lab.BASE + "/clients")
            self.assertEqual(verify.call_count, 2)
            for path in ("/admin/realms/accesstwin-demo-tech/users", lab.BASE + "/../master",
                         lab.BASE + "/users/%2e%2e", "http://localhost:8080"):
                with self.assertRaisesRegex(checks.LabFailure, "A01"):
                    api._request(path)
                with self.assertRaisesRegex(checks.LabFailure, "A01"):
                    self.lab.request("GET", path)

    def test_process_backstops(self):
        for event, value in [("socket.connect", (None, ("127.0.0.1", 8080))),
                             ("socket.connect", (None, ("127.0.0.1", 5433))),
                             ("sqlite3.connect", ("example.db",)), ("import", ("sklearn",))]:
            with self.assertRaises(checks.LabFailure):
                lab.isolation(event, value)

    def inspection(self, **override):
        fields = dict(zip(lab.FIELDS, [self.lab.cid, "/" + self.lab.name, self.lab.image,
                      {lab.LABEL: self.lab.run}, lab.BIND, "bridge", None, "none", True,
                      lab.BIND, False]))
        fields.update(override)
        return " ".join(json.dumps(v) for v in fields.values())

    @patch("risk_lab.docker")
    def test_cleanup_refuses_unowned_or_unexpected_containers(self, docker):
        for field, value in [("Id", "f"*64), ("Name", "/other"), ("Config.Labels", {}),
                             ("HostConfig.PortBindings", {}), ("HostConfig.NetworkMode", "host"),
                             ("Image", "different"), ("HostConfig.Privileged", True)]:
            docker.return_value = self.inspection(**{field:value})
            with self.assertRaises(checks.LabFailure):
                self.lab.cleanup()
        self.assertTrue(all(c.args[0] == "container" for c in docker.call_args_list))
        docker.return_value = self.inspection()
        with patch("builtins.print"):
            self.lab.cleanup()
        docker.assert_called_with("rm", "--force", self.lab.cid)

    @patch("risk_lab.docker")
    def test_live_binding_and_state(self, docker):
        for field in ("NetworkSettings.Ports", "State.Running"):
            docker.return_value = self.inspection(**{field:False if field == "State.Running" else {}})
            with self.assertRaisesRegex(checks.LabFailure, "A02"):
                self.lab.verify()
        docker.return_value = self.inspection()
        self.assertEqual(self.lab.verify(), self.lab.cid)

    @patch("risk_lab.docker")
    def test_cached_only_no_password_in_docker_config(self, docker):
        self.lab.create()
        args = docker.call_args.args
        self.assertIn("--pull=never", args)
        self.assertIn("127.0.0.1:18080:8080", args)
        self.assertIn("--db=dev-mem", args[-1])
        self.assertFalse(any("PASSWORD=" in item for item in args))

    def test_provisioning_contract_offline(self):
        from uuid import uuid4
        ids = {name: str(uuid4()) for name in ("accesstwin-sync", "realm-management", checks.API,
                                               "bot", "alex", "roles", "kc-admin-api")}
        assignments = []
        scopes = {"roles"}

        def fake(method, path, token=None, body=None):
            lab.check_route(method, path)
            if path == lab.LOGIN:
                return {"access_token": "offline"}
            if path == "/admin/realms":
                self.assertEqual(body["realm"], "accesstwin-risk-lab")
                return
            self.assertTrue(path.startswith(lab.BASE + "/"))
            suffix = path[len(lab.BASE):]
            if method == "POST":
                if "/role-mappings/" in suffix or "/scope-mappings/" in suffix:
                    assignments.append({role["name"] for role in body})
                return
            if suffix.startswith("/clients?"):
                name = suffix.split("=")[1]
                return [dict(id=ids[name], clientId=name)]
            if suffix.startswith("/users?"):
                return [dict(id=ids["alex"], username="alex.reviewer", enabled=True)]
            if "/roles/" in suffix:
                return dict(name=suffix.split("/")[-1], containerId=suffix.split("/")[2])
            if suffix.endswith("/service-account-user"):
                return dict(id=ids["bot"])
            if suffix == "/client-scopes":
                return [dict(name=k, id=ids[k]) for k in ("roles", "kc-admin-api")]
            if method == "PUT":
                self.assertTrue(suffix.endswith(ids["kc-admin-api"]))
                scopes.add("kc-admin-api")
                return
            if suffix.endswith("/default-client-scopes"):
                return [dict(name=k) for k in scopes]
            raise AssertionError("Unexpected endpoint")

        with patch.object(self.lab, "request", side_effect=fake):
            _, uid = lab.provision(self.lab, "offline")
        self.assertEqual(uid, ids["alex"])
        grants = {"view-users", "view-realm", "view-clients"}
        self.assertEqual(assignments, [{"auditor", "organization-admin"}, grants, grants])

    def test_low_resources_stop_before_docker(self):
        for ram, free in ((1024, 600), (4096, 100)):
            with patch.object(lab, "available_ram", return_value=ram*lab.MIB), \
                    patch.object(lab.shutil, "disk_usage") as usage, patch("builtins.print"), \
                    patch.object(lab, "docker") as docker:
                usage.return_value.free = free*lab.MIB
                with self.assertRaisesRegex(checks.LabFailure, "capacity"):
                    lab.preflight()
                docker.assert_not_called()

    def test_no_implicit_run(self):
        with patch("sys.argv", ["risk_lab.py", "--check"]), patch.object(lab, "preflight"), \
                patch.object(lab.Lab, "create") as create:
            lab.main()
            create.assert_not_called()


if __name__ == "__main__":
    unittest.main()
