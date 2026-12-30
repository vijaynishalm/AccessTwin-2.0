"""Offline tests only. Never start a browser, listener or live HTTP connection."""
import asyncio
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import test_keycloak_login as helper

OWN, OTHER = UUID(int=1), UUID(int=2)


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.scope = dict(organization_id=str(OWN), snapshot_id=str(UUID(int=3)))
        self.status = dict(**self.scope, published_at="2026-12-30T00:00:00Z",
                           humans=8, services=3, clients=13, groups=4, roles=49)
        self.rows = {
            name: [dict(**self.scope, id=f"{name}-{i}", display_label="private-label")
                   for i in range(count)]
            for name, count in dict(identities=11, clients=13, groups=4, roles=49).items()
        }
        for i, row in enumerate(self.rows["identities"]):
            row["service_client_id"] = f"clients-{i}" if i < 3 else None

    def run_inventory(self, fault=None):
        foreign = []

        def request(label, path, token, expected, validate=None):
            self.assertEqual(token, "private-token")
            url = urlsplit(path)
            if url.path.startswith(f"/api/v1/organizations/{OTHER}/"):
                foreign.append(url.path.split(str(OTHER) + "/")[1])
                self.assertEqual(expected, 403)
                return fault != "foreign"
            self.assertTrue(url.path.startswith(f"/api/v1/organizations/{OWN}/"))
            self.assertEqual(expected, 200)
            query = parse_qs(url.query)
            if url.path.endswith("/sync/status"):
                self.assertEqual(query["limit"], ["1"])
                return validate(dict(items=[] if fault == "empty" else [self.status], has_more=False))
            self.assertEqual(query["snapshot_id"], [self.scope["snapshot_id"]])
            start, limit = int(query["offset"][0]), int(query["limit"][0])
            rows = self.rows[url.path.split("/")[-1]]
            items = rows[start:start + limit]
            page = dict(items=items, has_more=start + limit < len(rows),
                        snapshot_id=self.scope["snapshot_id"])
            if start == 3 and len(rows) == 49:
                if fault == "duplicate":
                    items[0] = rows[0]
                if fault == "order":
                    items.reverse()
                if fault == "more":
                    page["has_more"] = False
                if fault == "drift":
                    page["snapshot_id"] = str(OTHER)
            return validate(page)

        output = io.StringIO()
        with patch.object(helper, "check", request), redirect_stdout(output):
            ok = helper.verify_inventory("private-token", OWN, OTHER)
        self.assertCountEqual(foreign, ["sync/status", "identities", "clients", "groups", "roles"])
        self.assertNotIn("private", output.getvalue())
        self.assertNotIn(str(OWN), output.getvalue())
        return ok

    def test_published(self):
        self.assertTrue(self.run_inventory())

    def test_failures(self):
        for fault in ("empty", "foreign", "more", "duplicate", "order", "drift"):
            with self.subTest(fault=fault):
                self.assertFalse(self.run_inventory(fault))

    def test_misreported_counts(self):
        for field in ("humans", "services", "roles", "clients", "groups"):
            with patch.dict(self.status, {field: 0}):
                self.assertFalse(self.run_inventory())

    def test_wrong_service_links(self):
        for link in (None, "clients-1", "unknown"):
            self.rows["identities"][0]["service_client_id"] = link
            self.assertFalse(self.run_inventory())

    def test_foreign_row(self):
        self.rows["groups"][0]["organization_id"] = str(OTHER)
        self.assertFalse(self.run_inventory())

    def test_extra_row(self):
        self.rows["roles"].append(dict(**self.scope, id="extra"))
        self.assertFalse(self.run_inventory())


class LoginTests(unittest.TestCase):
    def run_checks(self, role="security-analyst", extra=None, foreign=403, global_status=403,
                   granted=None, approval=None):
        permissions = sorted(helper.EXPECTED[granted or role]) + (extra or [])
        body = json.dumps({"organization_id": str(OWN), "permissions": permissions}).encode()
        if approval is None:
            approval = 204 if role == "organization-admin" else 403
        statuses = [200, 401, 401, 200, global_status, 204, approval, foreign]
        connections = [MagicMock() for _ in statuses]
        for connection, status in zip(connections, statuses):
            response = connection.getresponse.return_value.__enter__.return_value
            response.status = status
            response.read.return_value = body
        output = io.StringIO()
        with patch.object(helper.http.client, "HTTPConnection", side_effect=connections), \
                redirect_stdout(output):
            ok = helper.verify("private-access", "private-id", role, OTHER)
        self.assertNotIn("private", output.getvalue())
        self.assertNotIn(str(OWN), output.getvalue())
        self.assertEqual(connections[2].request.call_args.kwargs["headers"], {})
        self.assertEqual(connections[5].request.call_args.args[1], f"{helper.ORGS}/{OWN}/identities")
        self.assertEqual(connections[7].request.call_args.args[1], f"{helper.ORGS}/{OTHER}/identities")
        self.assertTrue(all(c.close.called and c.request.call_count == 1 for c in connections))
        self.output = output.getvalue()
        return ok

    def test_analyst_session(self):
        self.assertFalse(self.run_checks("auditor", granted="security-analyst"))
        self.assertIn("Expected permissions: audit.view, identities.view, risks.view", self.output)
        self.assertIn("Unexpected permissions: remediation.recommend, risks.investigate, simulations.run", self.output)
        self.assertFalse(self.run_checks("organization-admin", granted="security-analyst", approval=403))
        self.assertIn("Missing permissions: remediation.approve, resources.manage", self.output)
        self.assertIn("Own approval HTTP 403 FAIL", self.output)
        self.assertFalse(self.run_checks("organization-admin", approval=403))

    def test_unknown_invalid_and_duplicate(self):
        for entry in ("private-value", {}, "audit.view"):
            self.assertFalse(self.run_checks(extra=[entry]))
        self.assertFalse(self.run_checks(extra=["organizations.manage"]))
        self.assertIn("Unexpected permissions: organizations.manage", self.output)

    def test_repeated_windows_login(self):
        def open_browser(url):
            loop = asyncio.get_running_loop()
            self.assertIsInstance(loop, asyncio.SelectorEventLoop)
            state = parse_qs(urlsplit(url).query)["state"][0]
            handle = server.call_args.args[0]
            loop.create_task(handle(self.callback_reader(f"state={state}&code=code"), writer))
            return True

        with patch.object(helper.sys, "platform", "win32"), \
                patch.object(asyncio, "start_server", return_value=MagicMock()) as server, \
                patch.object(helper.webbrowser, "open", open_browser):
            for _ in range(5):
                writer = MagicMock(drain=AsyncMock(), wait_closed=AsyncMock())
                self.assertEqual(helper.run_login("verifier"), "code")
                writer.close.assert_called_once()
                writer.wait_closed.assert_awaited_once()

    def test_roles(self):
        for role in helper.EXPECTED:
            with self.subTest(role=role):
                self.assertTrue(self.run_checks(role))

    def test_excess_grants(self):
        self.assertFalse(self.run_checks(extra=["remediation.approve"]))

    def test_foreign_or_global_access(self):
        self.assertFalse(self.run_checks(foreign=204))
        self.assertFalse(self.run_checks(global_status=204))

    def test_redirect(self):
        self.assertFalse(self.run_checks(foreign=302))

    def test_pkce(self):
        verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
        query = parse_qs(urlsplit(helper.authorization_url(verifier, "state")).query)
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(query["code_challenge"], ["E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"])
        self.assertEqual(query["response_mode"], ["form_post"])
        self.assertEqual(query["prompt"], ["login"])
        self.assertEqual(query["state"], ["state"])

    def callback_reader(self, body):
        reader = asyncio.StreamReader()
        reader.feed_data(("POST /auth/callback HTTP/1.1\r\nHost: localhost:5173\r\n"
                          "Content-Type: application/x-www-form-urlencoded\r\n"
                          f"Content-Length: {len(body)}\r\n\r\n{body}").encode())
        return reader

    def test_state(self):
        async def callback(body):
            return await helper.read_callback(self.callback_reader(body), "expected")

        self.assertEqual(asyncio.run(callback("state=expected&code=test")), "test")
        for body in ("code=test", "state=wrong&code=test", "state=expected&state=x&code=test"):
            with self.assertRaises(ValueError):
                asyncio.run(callback(body))
