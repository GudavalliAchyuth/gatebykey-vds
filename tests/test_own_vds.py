"""Only synthetic local inputs. These tests never register, start units or call a provider."""

from io import BytesIO
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import free
import vds_agent

APP = """from openai import OpenAI
chat = OpenAI()
reply = chat.chat.completions.create(model="sample", messages=[], max_tokens=8)
"""


class RegistrationBoundaries(unittest.TestCase):
    def test_only_approved_files_travel_to_node(self):
        with ZipFile(BytesIO(free.archive())) as bundle:
            self.assertLess(len(bundle.namelist()), 20)
            self.assertIn("__main__.py", bundle.namelist())
            self.assertIn("gate_connector/executor.py", bundle.namelist())
            for name in bundle.namelist():
                self.assertTrue(name.endswith(".py"))
                self.assertNotIn("..", name)
                self.assertTrue(
                    name == "__main__.py" or name.startswith("gate_connector/")
                )
        self.assertEqual(vds_agent.ORIGIN, "https://api.openai.com")
        self.assertEqual(vds_agent.RELAY, free.connect.BASE)

    def test_verified_ssh_only(self):
        state = dict(binding="a" * 32, signer="b" * 64)
        with patch.object(free.subprocess, "run") as run:
            for host in (
                "-oProxyCommand=x",
                "node extra",
                "ssh://example.org",
                "node\n",
            ):
                with self.assertRaises(free.Review):
                    free.agent(dict(state, vds=host), "prepare")
            run.assert_not_called()
            run.return_value = SimpleNamespace(returncode=0, stdout=b"{}")
            free.agent(dict(state, vds="vds"), "install", transfer="opaque-fixture")
            argv = run.call_args.args[0]
            self.assertIn("StrictHostKeyChecking=yes", argv)
            self.assertIn("BatchMode=yes", argv)
            self.assertNotIn("opaque-fixture", " ".join(argv))
            self.assertIn(b"opaque-fixture", run.call_args.kwargs["input"])

    def test_key_source_is_local_and_private(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(Path, "home", return_value=Path(tmp)),
        ):
            parent = Path(tmp) / ".gatebykey/import"
            parent.mkdir(mode=0o700, parents=True)
            file = parent / "openai.key"
            key = "sk-test-" + "x" * 25
            file.write_text(key)
            file.chmod(0o644)
            with self.assertRaises(ValueError):
                vds_agent.secret_file()
            file.chmod(0o600)
            self.assertEqual(vds_agent.secret_file(), key)
            vds_agent.validate(key)
            for bad in [
                "sk-keyguard-" + "a" * 30,
                "sk-ant-" + "a" * 30,
                "",
                key + "\n",
            ]:
                with self.assertRaises(ValueError):
                    vds_agent.validate(bad)

    @unittest.skipUnless(sys.version_info >= (3, 12), "Python 3.12+")
    def test_migration_must_be_explicit_and_probe_authorized(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, {}, clear=True),
            patch.object(free.connect, "load") as sdk,
        ):
            root = Path(tmp).resolve()
            (root / "app.py").write_text(APP)
            secret = root / ".env"
            raw = b"OPENAI_API_KEY=sk-keyguard-live-synthetic0123456789\n"
            secret.write_bytes(raw)
            secret.chmod(0o600)
            for move, probe, source in [
                (True, False, True),
                (False, True, True),
                (True, True, False),
                (True, True, True),
            ]:
                args = SimpleNamespace(
                    vds="my-vds",
                    here=False,
                    move=move,
                    probe=probe,
                    from_dotenv=source,
                    max_tokens=8,
                    max_calls=2,
                )
                with self.assertRaises(free.Review):
                    free.register(args, root, None, None, {})
            sdk.assert_not_called()
            self.assertEqual(secret.read_bytes(), raw)
            self.assertEqual((root / "app.py").read_text(), APP)

    def test_revocation_failure_keeps_retry_state(self):
        with (
            patch.object(free, "control", return_value="revoked"),
            patch.object(free, "agent", side_effect=free.Review("offline")),
            patch.object(free.connect, "cleanup") as cleanup,
        ):
            with self.assertRaises(free.Review):
                free.remove(None, None, {"node": "a" * 64}, None, object())
            cleanup.assert_not_called()
