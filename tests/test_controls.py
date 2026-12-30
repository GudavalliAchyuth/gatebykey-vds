"""Self-contained policy and delivery fixtures. No project, provider or private SDK needed."""
import json
import sqlite3
from contextlib import closing
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from gate_connector import executor, node, secure
from gate_connector.local_policy import check_profile
from system.network import render


class Controls(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = self.home = Path(tmp.name)
        self.node_key = node.SigningKey.generate()
        self.public = self.node_key.verify_key.encode().hex()
        self.signer = node.SigningKey.generate()
        self.route = dict(tenant="demo", project=str(uuid4()), node=self.public, url="https://gatebykey.com")
        self.account = str(uuid4())
        self.policy = dict(operation="chat", origin="https://api.openai.com", models=["fixture"],
                           max_calls=1, max_tokens=16, signer=self.signer.verify_key.encode().hex())
        (home / "runtime").mkdir(mode=0o700)
        executor.initialize(home / "runtime/journal.db")
        (home / "node.json").write_bytes(secure.encode(self.route))
        (home / (self.account + ".policy.json")).write_bytes(secure.encode(self.policy))
        self.credential = uuid4().hex
        (home / (self.account + ".box")).write_bytes(secure.seal(self.public, dict(
            account=self.account, project=self.route["project"], credentials={"api_key": self.credential})))
        self.cfg = node.base_config(home)
        self.send = self.enterContext(patch.object(executor, "_send", return_value={"text": "fake-answer"}))
        self.network = self.enterContext(patch("socket.socket.connect", side_effect=AssertionError("Offline only")))

    def tearDown(self):
        self.network.assert_not_called()

    def fixture(self, model="fixture"):
        route = dict(self.route, account=self.account, operation="chat", id=uuid4().hex,
                     expires_at=int(time.time()) + 60)
        del route["url"]
        chat = dict(model=model, messages=[dict(role="user", content="fake-question")], max_tokens=8)
        box = secure.sealed_field(self.public, "request", {"route": route, "input": chat})
        intent = dict(route, input={"sealed": box})
        return dict(approval=secure.sign(self.signer, "intent", intent), job=secure.chat_job(intent))

    def test_delivery_quota_and_replay(self):
        packet = self.fixture()
        result = node.deliver(packet, self.cfg, self.node_key)
        self.assertEqual(secure.verify(self.public, "reply", result)["result"]["status"], "completed")
        for value in (self.credential, "fake-question", "fake-answer"):
            self.assertNotIn(value, json.dumps([packet, result]))
        self.assertEqual(node.deliver(packet, self.cfg, self.node_key), result)
        again = node.deliver(self.fixture(), self.cfg, self.node_key)
        self.assertEqual(again["data"]["result"]["status"], "quota_exhausted")
        self.send.assert_called_once()

    def test_revocation_after_poll_blocks_cache_and_new_requests(self):
        packet = self.fixture()
        node.deliver(packet, self.cfg, self.node_key)
        path = self.home / (self.account + ".policy.json")
        path.unlink()
        for request in (packet, self.fixture()):
            reply = node.deliver(request, self.cfg, self.node_key)
            self.assertEqual(reply["data"]["result"], {"status": "denied"})
        path.write_bytes(secure.encode(dict(self.policy, max_calls=2)))
        self.assertEqual(node.deliver(packet, self.cfg, self.node_key)["data"]["result"], {"status": "denied"})
        path.write_bytes(secure.encode(self.policy))
        (self.home / (self.account + ".box")).unlink()
        self.assertEqual(node.deliver(packet, self.cfg, self.node_key)["data"]["result"], {"status": "denied"})
        self.send.assert_called_once()

    def test_failed_reply_insert_rolls_back_completion_without_retry(self):
        packet = self.fixture()
        with closing(sqlite3.connect(self.cfg["state"])) as db:
            db.execute("CREATE TABLE replies (fingerprint TEXT PRIMARY KEY, expires INTEGER, sealed BLOB)")
            db.execute("""CREATE TRIGGER reject_cache BEFORE INSERT ON replies
                          BEGIN SELECT RAISE(ABORT,'storage unavailable'); END""")
            with self.assertRaises(sqlite3.IntegrityError):
                node.deliver(packet, self.cfg, self.node_key)
            self.assertEqual(db.execute("SELECT status FROM attempts").fetchall(), [("unknown",)])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM replies").fetchone(), (0,))
        again = node.deliver(packet, self.cfg, self.node_key)
        self.assertEqual(again["data"]["result"], {"status": "duplicate_unknown"})
        self.send.assert_called_once()

    def test_policy_denial(self):
        reply = node.deliver(self.fixture("not-approved"), self.cfg, self.node_key)
        self.assertEqual(reply["data"]["result"], {"status": "denied"})
        self.send.assert_not_called()

    def test_local_policy_schema(self):
        for setting in ({"models": "fixture"}, {"models": []}, {"max_calls": True}, {"max_tokens": 0},
                        {"origin": "http://example.com"}, {"origin": "https://example.com:8443"}):
            with self.subTest(setting=setting), self.assertRaises(ValueError):
                check_profile({**self.policy, **setting})

    def test_checkout_configuration(self):
        example = Path(__file__).resolve().parents[1] / "gate_connector/stripe.example.json"
        policy = dict(json.loads(example.read_text()), signer=self.policy["signer"])
        check_profile(policy)
        for setting in ({"max_amount_minor": 0}, {"currencies": "EUR"}, {"origin": "https://example.com"},
                        {"checkout_origin": "https://example.com"}, {"cancel_url": "http://shop.example"},
                        {"checkout_origin": "https://checkout.stripe.com:443"}):
            with self.subTest(setting=setting), self.assertRaises(ValueError):
                check_profile({**policy, **setting})

    def test_network_destinations(self):
        pins = dict(dns=["192.0.2.1"], https=["192.0.2.2", "2001:db8::1"])
        rules = render(pins)
        self.assertIn("ip daddr { 192.0.2.2 } tcp dport 443", rules)
        self.assertIn("ip6 daddr { 2001:db8::1 } tcp dport 443", rules)
        for item in ([], ["*"], ["192.0.2.0/24"], ["localhost"], ["::1"]):
            with self.subTest(item=item), self.assertRaises(ValueError):
                render(dict(pins, https=item))
