"""Synthetic graph and loopback HTTP doubles only."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
import unittest
from unittest.mock import MagicMock, patch
from uuid import UUID

import test_keycloak_login as helper
import simulation_verification as verification

OWN, OTHER = UUID(int=1), UUID(int=2)
SID = str(UUID(int=3))
USER, CHILD, ROOT = "human:private", "group:child", "group:root"
BUNDLE, READ = "role:bundle", "role:read"


class SimulationChecks(unittest.TestCase):
    def setUp(self):
        self.graph = dict(nodes=[
            dict(id=k, type=k.split(":")[0], label=k, enabled=True)
            for k in (USER, CHILD, ROOT, BUNDLE, READ)
        ], edges=[verification.edge_dict(edge) for edge in [
            (USER, CHILD, "member_of"), (CHILD, ROOT, "parent_group"),
            (ROOT, BUNDLE, "group_role"), (BUNDLE, READ, "composite_role"),
            (USER, READ, "direct_role"), (USER, BUNDLE, "inherited_role"),
            (USER, READ, "inherited_role"),
        ]])

    def test_independent_differences(self):
        cases, _, alternative = verification.plan(self.graph, OWN, SID)
        self.assertTrue(alternative)
        self.assertEqual(len(cases), 3)
        for request, expected in cases:
            direct = request["changes"][0]["relationship"] == "direct_role"
            self.assertEqual(expected["result"]["affected"], [
                dict(identity_id=USER, removed=[] if direct else [BUNDLE],
                     preserved=[BUNDLE, READ] if direct else [READ], required_lost=None)])
        self.graph["edges"].pop()
        with self.assertRaises(ValueError):
            verification.plan(self.graph, OWN, SID)

    def test_nonzero_search_without_requirements(self):
        self.graph["nodes"][0]["enabled"] = False
        self.graph["nodes"][-1]["label"] = "organization-admin"
        self.graph["nodes"].append(dict(id="client:api", type="client", label="accesstwin-api"))
        self.graph["edges"].append(verification.edge_dict(("client:api", READ, "owns_role")))
        _, report, _ = verification.plan(self.graph, OWN, SID)
        self.assertEqual(report["eligible_edges"], 3)
        self.assertEqual(report["rejected_unknown"], 6)
        self.assertFalse(verification.validate(json.dumps(dict(report, evaluated=0)), report))

    def test_no_alternative(self):
        self.graph["edges"].pop(4)
        cases, _, alternative = verification.plan(self.graph, OWN, SID)
        self.assertFalse(alternative)
        self.assertEqual(cases[0][1]["result"]["affected"][0]["removed"], [BUNDLE, READ])

    def run_probes(self, role="security-analyst", fault=None):
        graph = json.dumps(self.graph).encode()
        cases, scope, _ = verification.plan(self.graph, OWN, SID)
        calls = []

        def connect(*args, **kwargs):
            conn = MagicMock()
            def request(method, path, headers, body=None):
                response = conn.getresponse.return_value.__enter__.return_value
                resource = path.split("?")[0].split("/")[-1]
                calls.append((method, path, headers, body))
                if resource == "graph":
                    response.status = 200
                    response.read.return_value = graph + (b" " if fault == "mutated" else b"")
                    return
                payload = json.loads(body)
                if "Authorization" not in headers:
                    status, data = (200 if fault == "anonymous" else 401), dict(detail="Unauthorized")
                elif str(OTHER) in path or role == "auditor":
                    status, data = 403, dict(detail="Forbidden")
                    if fault == ("foreign" if str(OTHER) in path else "role"):
                        status = 200
                    if fault == "leak":
                        data["debug"] = "private-access"
                elif resource == "simulations":
                    status = 200
                    data = deepcopy(next(result for req, result in cases if req == payload))
                    if fault == "lost":
                        data["result"]["affected"][0]["preserved"] = []
                    if fault == "safety":
                        data["result"]["safety"] = "declared_access_preserved"
                    if fault == "snapshot":
                        data["snapshot_id"] = str(OTHER)
                else:
                    status = 403 if fault == "recommend" else 200
                    data = dict(scope, safety_unknown=fault != "known")
                response.status = status
                response.read.return_value = json.dumps(data).encode()
            conn.request.side_effect = request
            return conn

        output = io.StringIO()
        with patch.object(helper.http.client, "HTTPConnection", connect), redirect_stdout(output):
            passed = helper.verify_simulation("private-access", OWN, OTHER, SID, graph, role)
        for marker in ("private", SID, str(OWN), str(OTHER), ROOT, READ, BUNDLE):
            self.assertNotIn(marker, output.getvalue())
        self.assertEqual(calls[-1][:2], ("GET", f"{helper.INVENTORY}/{OWN}/graph?snapshot_id={SID}"))
        for resource in ("simulations", "recommendations"):
            probes = [c for c in calls if f"/{resource}?" in c[1]]
            self.assertGreaterEqual(len(probes), 3)
            self.assertTrue(any("Authorization" not in c[2] for c in probes))
            self.assertTrue(any(str(OTHER) in c[1] for c in probes))
            for method, path, headers, payload in probes:
                self.assertEqual(method, "POST")
                self.assertTrue(path.endswith("?snapshot_id=" + SID))
                self.assertEqual(headers["Content-Type"], "application/json")
                self.assertNotIn("required", json.loads(payload))
                if resource == "recommendations":
                    self.assertEqual(json.loads(payload), {"identity_id": USER})
        return passed

    def test_roles_and_failures(self):
        for role in helper.EXPECTED:
            with self.subTest(role=role):
                self.assertTrue(self.run_probes(role))
        self.assertFalse(self.run_probes("auditor", "role"))
        for fault in ("mutated", "anonymous", "foreign", "leak", "lost", "safety",
                      "snapshot", "recommend", "known"):
            with self.subTest(fault=fault):
                self.assertFalse(self.run_probes(fault=fault))

    def test_cli_includes_previous_checks(self):
        def auth(label, path, token, expected, validate=None):
            return not validate or validate(dict(organization_id=str(OWN), permissions=list(helper.READ)))

        with patch.object(helper.sys, "argv", ["login", "--simulation", "--role", "auditor",
                                               "--other-organization", str(OTHER)]), \
                patch.object(helper, "run_login", return_value="code") as login, \
                patch.object(helper, "exchange", return_value=("access", "identity")), \
                patch.object(helper, "check", side_effect=auth), \
                patch.object(helper, "verify_inventory", return_value=True) as inventory, \
                redirect_stdout(io.StringIO()):
            self.assertEqual(helper.main(), 0)
            login.assert_called_once()
            inventory.assert_called_once_with("access", OWN, OTHER, graph=True,
                                              risk_id_token="identity", hybrid=True,
                                              simulation_role="auditor")
