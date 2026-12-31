"""Offline Cloud Free regressions. Never call a provider or the hosted service."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import cloud
import owner
from integrate import Review, runtime


class BetaTests(unittest.TestCase):
    def test_one_profile_signs_distinct_bindings(self):
        import hashlib
        import json
        from nacl.signing import SigningKey, VerifyKey

        def encode(data):
            return json.dumps(data, sort_keys=True).encode()

        def sign(key, scope, data):
            return dict(
                data=data, sig=key.sign(scope.encode() + encode(data)).signature.hex()
            )

        from types import SimpleNamespace

        sdk = SimpleNamespace(
            SigningKey=SigningKey,
            sign=sign,
            digest=lambda x: hashlib.sha256(encode(x)).hexdigest(),
        )
        with (
            tempfile.TemporaryDirectory() as work,
            patch.object(Path, "home", return_value=Path(work).resolve()),
        ):
            packets = [
                cloud.registration(sdk, SigningKey.generate(), dict(account=str(i)))
                for i in range(2)
            ]
            first, second = [p["data"]["membership"] for p in packets]
            self.assertEqual(first["data"]["user"], second["data"]["user"])
            self.assertNotEqual(
                first["data"]["registration"], second["data"]["registration"]
            )
            VerifyKey(bytes.fromhex(first["data"]["user"])).verify(
                b"gbk-cloud-user-v1" + encode(first["data"]),
                bytes.fromhex(first["sig"]),
            )
            path = Path.home() / ".gatebykey/cloud-owner.key"
            self.assertEqual(path.stat().st_mode & 0o077, 0)
            self.assertNotIn(path.read_bytes().hex(), repr(packets))

    def test_mode_is_bound_to_owner_proof(self):
        from types import SimpleNamespace

        sdk = SimpleNamespace(
            seal=lambda pin, data: b"sealed",
            sign=lambda key, name, data: dict(data=data),
        )
        cfg = dict(account="test", node="test", project="example")
        for daily in (True, False):
            with patch.object(sdk, "seal", return_value=b"sealed") as seal:
                packet = owner.request(
                    (sdk, (cfg, None, None, None)), "renew", "123456", None, daily
                )
                self.assertIs(packet["authorization"]["data"]["daily"], daily)
                self.assertIs(seal.call_args.args[1]["daily"], daily)
                self.assertNotIn("code", packet["authorization"]["data"])

    def test_denies_non_fixture_before_upload(self):
        with patch.object(runtime.bridge, "cloud_call") as send:
            with self.assertRaises(Review):
                owner.request(
                    (None, ({}, None, None, None)), "activate", "123456", "wrong-format"
                )
            send.assert_not_called()

    def test_no_live_transport_or_redirect(self):
        self.assertEqual(cloud.BASE, "https://gatebykey.com/cloud-beta")
        with patch.object(runtime.bridge.http.client, "HTTPSConnection") as conn:
            reply = conn.return_value.getresponse.return_value.__enter__.return_value
            reply.status = 302
            reply.read.return_value = b""
            with self.assertRaises(cloud.HTTPError):
                cloud.archive()
            self.assertEqual(conn.call_args.args[0], "gatebykey.com")
            conn.return_value.request.assert_called_once_with(
                "GET", "/cloud-beta/connect/sdk.zip"
            )
            with self.assertRaises(ValueError):
                runtime.bridge.cloud_exchange(
                    action="other", body=b"{}", token="x" * 43
                )
            self.assertEqual(conn.return_value.request.call_count, 1)

    def test_untrusted_sdk_not_imported(self):
        with tempfile.TemporaryDirectory() as work:
            with self.assertRaises(Review):
                cloud.connect.load(
                    Path(work), install=True, pinned_archive=b"invalid-fixture"
                )
            self.assertFalse((Path(work) / "sdk").exists())

    def test_competing_service_blocked(self):
        with (
            patch.dict(cloud.os.environ, {"OPENAI_API_KEY": "fake-test-only"}),
            patch.object(cloud, "provision") as begin,
        ):
            with self.assertRaises(Review):
                cloud.run(type("Args", (), {"action": "register"})())
            begin.assert_not_called()


if __name__ == "__main__":
    unittest.main()
