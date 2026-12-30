"""Node-only tests, with synthetic local credentials and no real network."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from gate_connector import node, selfhost
from gate_connector.secure import open_credentials, verify


class NodeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.addCleanup(os.umask, os.umask(0o077))
        self.invoke("node-key")
        self.key = node.private(self.home / "node.key")
        self.public = self.key.verify_key.encode().hex()

    def invoke(self, *args):
        with patch.object(sys, "argv", ["selfhost", "--home", str(self.home), *args]), \
                contextlib.redirect_stdout(io.StringIO()):
            selfhost.main()

    def test_identity_is_not_replaced(self):
        self.assertTrue((self.home / "runtime/journal.db").is_file())
        with self.assertRaises(ValueError):
            self.invoke("node-key")
        self.assertEqual(self.key.encode(), (self.home / "node.key").read_bytes())

    def test_only_node_operations_to_gatebykey(self):
        with patch.object(node, "build_opener") as network:
            for url, action in (("https://example.com", "pull"),
                                ("https://gatebykey.com", "installed"),
                                ("http://gatebykey.com", "pull"),
                                ("https://gatebykey.com", "other")):
                with self.assertRaises(ValueError):
                    node.call(url, action, {})
            network.assert_not_called()

    def test_pair_store_poll_and_revoke(self):
        account, project = str(uuid4()), str(uuid4())
        signer = node.SigningKey.generate().verify_key.encode().hex()
        synthetic = uuid4().hex
        with patch.object(node, "call") as call, patch.object(node, "hidden", return_value="test"):
            self.invoke("join", "demo", project)
            url, action, packet = call.call_args.args
            self.assertEqual((url, action), ("https://gatebykey.com", "join"))
            self.assertEqual(verify(self.public, "join", packet)["project"], project)
        example = Path(__file__).resolve().parents[1] / "gate_connector/chat.example.json"
        with patch.object(node, "hidden") as prompt, self.assertRaises(ValueError):
            self.invoke("trust", account, signer, str(example), "--allow-origin", "https://example.com")
        prompt.assert_not_called()
        with patch.object(node, "hidden", return_value=synthetic):
            self.invoke("trust", account, signer, str(example), "--allow-origin", "https://api.openai.com")
        box = self.home / (account + ".box")
        self.invoke("check")
        with self.assertRaises(ValueError):
            node.tick(self.home, lambda *_: {"profile": {"account": account}})
        self.assertNotIn(synthetic.encode(), box.read_bytes())
        self.assertEqual(open_credentials(self.key, box.read_bytes())["credentials"]["api_key"], synthetic)
        self.assertEqual(node.base_config(self.home)["accounts"][account]["signer"], signer)
        def empty_queue(url, action, signed):
            self.assertEqual(action, "pull")
            self.assertEqual(verify(self.public, action, signed)["project"], project)
            self.assertNotIn(synthetic, json.dumps(signed))
            return {}
        self.assertFalse(node.tick(self.home, empty_queue))
        with patch.object(node, "hidden", return_value=uuid4().hex), self.assertRaises(ValueError):
            self.invoke("trust", account, signer, str(example), "--allow-origin", "https://api.openai.com")
        self.assertEqual(open_credentials(self.key, box.read_bytes())["credentials"]["api_key"], synthetic)
        self.invoke("revoke", account)
        self.invoke("revoke", account)
        with self.assertRaises(ValueError):
            self.invoke("check")
        self.assertFalse(box.exists())
        self.assertFalse(node.base_config(self.home)["accounts"])
