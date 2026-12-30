"""Local-only regression tests for the live activation boundaries."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import connect  # noqa: E402

APP = b"""from openai import OpenAI
chat = OpenAI()
reply = chat.chat.completions.create(model="sample", messages=[], max_tokens=8)
"""


@unittest.skipUnless(sys.version_info >= (3, 12), "Python 3.12+ required")
class LiveActivation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.root = base / "app"
        self.root.mkdir()
        self.source = self.root / "sample.py"
        self.source.write_bytes(APP)
        self.home = base / ("a" * 32)
        self.home.mkdir(mode=0o700)
        self.key = "OPENAI_API_KEY"
        self.state = dict(key_name=self.key)

    def test_bad_sdk_never_loaded(self):
        with patch.object(connect, "download", return_value=b"unreviewed"):
            with self.assertRaisesRegex(connect.Review, "sdk_version_mismatch"):
                connect.load(self.home, install=True)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_model_and_limits_before_network(self):
        with self.assertRaisesRegex(connect.Review, "check_token_limit"):
            connect.inspect(self.root, self.key, 7)
        self.source.write_bytes(APP.replace(b'"sample"', b"variable"))
        with self.assertRaisesRegex(connect.Review, "literal_model_required"):
            connect.inspect(self.root, self.key, 8)

    def test_only_confirmed_cancellation_discards_state(self):
        index = self.root.parent / "index.json"
        key = self.home / "app.key"
        key.write_bytes(b"fixture")
        state = dict(code="EXAMPLE")
        for reply in (TimeoutError(), ({}, {"state": "claimed"}), ({}, {"state": "pending"})):
            with patch.object(connect, "message", side_effect=[reply]), self.assertRaisesRegex(
                connect.Review, "cancel_unconfirmed"
            ):
                connect.cancel_pending(None, self.home, state, index)
            self.assertTrue(json.loads(index.read_bytes())["cleanup_pending"])
            self.assertTrue(key.exists())
        with patch.object(connect, "message", return_value=({}, {"state": "cancelled"})):
            connect.cancel_pending(None, self.home, state, index)
        self.assertFalse(index.exists())
        self.assertFalse(self.home.exists())

    def test_change_during_probe(self):
        snapshot, plan = connect.inspect(self.root, self.key, 8)
        self.assertEqual(plan["model"], "sample")
        self.source.write_bytes(APP + b"# other edit")
        with self.assertRaisesRegex(connect.Review, "source_changed"):
            connect.activate(self.root, self.home, self.state, snapshot, self.fail)
        self.assertEqual(self.source.read_bytes(), APP + b"# other edit")

    def test_rollback_after_switch(self):
        snapshot, _ = connect.inspect(self.root, self.key, 8)

        def lost_confirmation():
            self.assertTrue((self.root / "gatebykey_runtime" / "connection.id").exists())
            raise TimeoutError()

        with self.assertRaises(TimeoutError):
            connect.activate(self.root, self.home, self.state, snapshot, lost_confirmation)
        self.assertEqual(list(self.root.iterdir()), [self.source])
        self.assertEqual(self.source.read_bytes(), APP)

    def test_prepared_checkout_does_not_get_rewritten(self):
        connect.app.integrate(self.root, self.key, apply=True)
        snapshot, _ = connect.inspect(self.root, self.key, 8)
        previous = self.source.stat().st_mtime_ns
        connect.activate(self.root, self.home, self.state, snapshot, lambda: None)
        self.assertEqual(self.source.stat().st_mtime_ns, previous)
        self.assertEqual((self.root / "gatebykey_runtime" / "connection.id").read_text(), self.home.name)
