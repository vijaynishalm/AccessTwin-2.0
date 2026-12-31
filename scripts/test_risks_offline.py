"""Standalone risk verifier tests. All fixtures and HTTP responses are synthetic."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
import unittest
from unittest.mock import ANY, MagicMock, patch
from uuid import UUID, uuid5

import test_keycloak_login as helper

OWN, OTHER = UUID(int=1), UUID(int=2)
SID = str(UUID(int=3))


class RiskChecks(unittest.TestCase):
    def setUp(self):
        self.graph = dict(nodes=[
            dict(id="human:h", type="human", enabled=False, label="private-user"),
            dict(id="role:r", type="role", label="organization-admin"),
            dict(id="client:c", type="client", label="accesstwin-api"),
        ], edges=[
            dict(source="client:c", target="role:r", relationship="owns_role"),
            dict(source="human:h", target="role:r", relationship="direct_role"),
            dict(source="human:h", target="role:r", relationship="inherited_role"),
        ])
        scope = dict(organization_id=str(OWN), snapshot_id=SID, policy_version="014.1")
        self.role = dict(role_id="role:r", scope="client", name="organization-admin",
                         client_id="client:c", client="accesstwin-api", direct=True,
                         inherited=True, privilege_status="unapproved")
        self.finding = dict(
            **scope, identity_id="human:h", identity_type="human", rule_id="R003",
            finding_id=str(uuid5(OWN, f"{SID}|human:h|R003|014.1")), severity="medium",
            explanation="Disabled identity retains 1 privileged role(s). "
                        "This is latent access for review, not evidence of active use.",
            recommended_action="Confirm retention requirements and review the grants before re-enabling.",
            evidence=dict(enabled=False, service_client_id=None, roles=[self.role], count=1, limit=None),
        )
        self.data = dict(**scope, findings=[self.finding],
                         severity_counts=dict(high=0, medium=1, low=0),
                         evaluated_rules=["R001", "R002", "R003", "R004", "R005"])

    def run_checks(self, status=200, missing=401, foreign=403, replay=False, leak=False, hybrid=None):
        rules = json.dumps(self.data).encode()
        body = json.dumps(hybrid).encode() if hybrid is not None else rules
        if leak:
            denial = b'{"detail":"Unauthorized","secret":"private-value"}'
        else:
            denial = b'{"detail":"Unauthorized"}'
        responses = {
            "first": (status, body), "second": (200, body + b" " if replay else body),
            "missing": (missing, denial), "foreign": (foreign, b'{"detail":"Forbidden"}'),
        }
        calls = []

        def connection(*args, **kwargs):
            conn = MagicMock()

            def request(method, path, headers):
                if hybrid is not None and "/risks/hybrid" not in path:
                    response = conn.getresponse.return_value.__enter__.return_value
                    if not headers:
                        response.status, response.read.return_value = 401, b'{"detail":"Unauthorized"}'
                    elif str(OTHER) in path:
                        response.status, response.read.return_value = 403, b'{"detail":"Forbidden"}'
                    else:
                        response.status, response.read.return_value = 200, rules
                    return
                name = ("missing" if not headers else "foreign" if str(OTHER) in path
                        else "second" if calls else "first")
                calls.append((name, method, path, headers))
                response = conn.getresponse.return_value.__enter__.return_value
                response.status, response.read.return_value = responses[name]

            conn.request.side_effect = request
            return conn

        output = io.StringIO()
        with patch.object(helper.http.client, "HTTPConnection", connection), redirect_stdout(output):
            ok = helper.verify_risks("private-access", OWN, OTHER, SID, self.graph, "private-id",
                                     hybrid=hybrid is not None)
        for marker in ("private", "human:h", "role:r", "organization-admin", "client:c",
                       SID, str(OWN), str(OTHER), self.finding["finding_id"]):
            self.assertNotIn(marker, output.getvalue())
        self.assertEqual([r[0] for r in calls[-2:]], ["missing", "foreign"])
        for name, method, path, headers in calls:
            self.assertEqual(method, "GET")
            expected = (f"/api/v1/organizations/{OTHER}/risks" if name == "foreign" else
                        f"/api/v1/organizations/{OWN}/risks?snapshot_id={SID}")
            self.assertEqual(path, expected if hybrid is None else expected.replace("/risks", "/risks/hybrid"))
            self.assertEqual(headers, {} if name == "missing" else {"Authorization": "Bearer private-access"})
        if ok:
            self.assertEqual(len(calls), 4)
        return ok

    def test_valid_and_zero(self):
        self.assertTrue(self.run_checks())
        self.data["findings"] = []
        self.data["severity_counts"]["medium"] = 0
        self.assertFalse(self.run_checks())
        self.graph["nodes"][0]["enabled"] = True
        self.assertTrue(self.run_checks())

    def test_scope_policy_and_counts(self):
        for obj, field, change in [
            (self.data, "organization_id", str(OTHER)), (self.data, "snapshot_id", str(OTHER)),
            (self.data, "policy_version", "014.2"), (self.finding, "policy_version", "014.2"),
            (self.data, "evaluated_rules", ["R001"] * 5),
            (self.data["severity_counts"], "medium", True),
            (self.data["severity_counts"], "low", 1),
            (self.finding, "severity", "high"), (self.finding, "finding_id", "invalid"),
            (self.finding, "finding_id", SID), (self.finding, "snapshot_id", str(OTHER)),
            (self.finding, "identity_id", "human:other"),
        ]:
            with self.subTest(field=field), patch.dict(obj, {field: change}):
                self.assertFalse(self.run_checks())

    def test_duplicate(self):
        self.data["findings"].append(deepcopy(self.finding))
        self.data["severity_counts"]["medium"] = 2
        self.assertFalse(self.run_checks())

    def test_evidence(self):
        for field, value in [("role_id", "role:x"), ("client", "other"), ("scope", "realm"),
                             ("direct", False), ("inherited", False), ("inherited", 1),
                             ("privilege_status", "approved")]:
            with self.subTest(field=field), patch.dict(self.role, {field: value}):
                self.assertFalse(self.run_checks())
        with patch.dict(self.finding["evidence"], roles=[]):
            self.assertFalse(self.run_checks())
        self.graph["edges"].pop()
        self.assertFalse(self.run_checks())

    def test_leakage(self):
        for obj, field, value in [
            (self.data, "access_token", "private-access"),
            (self.finding, "explanation", "private-user"),
            (self.finding, "recommended_action", "private-id"),
            (self.role, "password", "private-value"),
            (self.finding["evidence"], "identity_label", "private-user"),
        ]:
            with self.subTest(field=field), patch.dict(obj, {field: value}):
                self.assertFalse(self.run_checks())
        self.assertFalse(self.run_checks(leak=True))

    def test_http_and_replay(self):
        for options in [dict(status=500), dict(missing=200), dict(foreign=200), dict(replay=True)]:
            with self.subTest(options=options):
                self.assertFalse(self.run_checks(**options))

    def test_hybrid(self):
        row = dict(identity_id="human:h", same_kind_peers=0, outside_normal_range=[],
                   isolation_forest=dict(score=0.7, threshold=0.7, flagged=True),
                   lof=dict(score=1.1, threshold=2.3, flagged=False),
                   agreement="split", advisory_review=True)
        result = dict(rules=deepcopy(self.data), model_status="available",
                      model_version="016.1-01582bfda0b7", experimental=True,
                      insufficient_data=True, outside_synthetic_size_range=True,
                      identity_count=1, identities=[row])
        self.assertTrue(self.run_checks(hybrid=result))
        for options in [dict(status=503), dict(missing=200), dict(foreign=200),
                        dict(replay=True), dict(leak=True)]:
            self.assertFalse(self.run_checks(hybrid=result, **options))
        for obj, key, value in [
            (result, "model_status", "disabled"), (result, "experimental", False),
            (result, "insufficient_data", False), (result, "outside_synthetic_size_range", False),
            (result, "identities", []), (result, "identities", [row, row]),
            (result["rules"], "snapshot_id", str(OTHER)),
            (result["rules"]["findings"][0], "severity", "high"),
            (result["rules"], "findings", []), (row, "agreement", "both_flagged"),
            (row, "advisory_review", False), (row, "lof", None),
            (row, "identity_id", "private-user"), (row, "debug", "private-access"),
            (row["lof"], "score", float("inf")), (row["lof"], "flagged", True),
            (row["isolation_forest"], "score", float("nan")),
            (row["isolation_forest"], "score", True),
        ]:
            with self.subTest(key=key), patch.dict(obj, {key: value}):
                self.assertFalse(self.run_checks(hybrid=result))

    def test_cli_reuses_login(self):
        def auth(label, path, token, expected, validate=None):
            return not validate or validate(dict(organization_id=str(OWN), permissions=list(helper.ANALYZE)))

        with patch.object(helper.sys, "argv", ["login", "--risks"]), \
                patch.object(helper, "run_login", return_value="code") as login, \
                patch.object(helper, "exchange", return_value=("access", "identity")), \
                patch.object(helper, "check", side_effect=auth), \
                patch.object(helper, "verify_inventory", return_value=False) as inventory, \
                redirect_stdout(io.StringIO()):
            self.assertEqual(helper.main(), 1)
            login.assert_called_once()
            inventory.assert_called_once_with("access", OWN, ANY, graph=True, risk_id_token="identity",
                                              hybrid=False)
            inventory.reset_mock()
            helper.sys.argv[1] = "--hybrid"
            self.assertEqual(helper.main(), 1)
            inventory.assert_called_once_with("access", OWN, ANY, graph=True, risk_id_token="identity",
                                              hybrid=True)
