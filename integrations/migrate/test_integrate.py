"""Fresh-project regression tests, no account, installed SDK or live provider needed."""

import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import integrate  # noqa: E402
import worker  # noqa: E402

SYNC = """from openai import OpenAI
client = OpenAI()
def ask(text):
    return client.chat.completions.create(model="sample", messages=[{"role":"user","content":text}]).choices[0].message.content
"""
ASYNC = """import os
from openai import AsyncOpenAI
client = AsyncOpenAI(api_key=os.environ["OPENAI_API_KEY"])
async def ask(text):
    result = await client.chat.completions.create(model="sample", messages=[{"role":"user","content":text}], max_tokens=8)
    return result.choices[0].message.content
"""


@unittest.skipUnless(sys.version_info >= (3, 12), "Python 3.12+ required")
class FreshProject(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "sample with spaces"
        self.root.mkdir()
        self.source = self.root / "app.py"
        self.source.write_bytes(SYNC.encode())
        self.pkg = self.root / "gatebykey_runtime"
        self.secret = secrets.token_hex(20)
        self.dotenv = self.root / ".env"
        self.dotenv.write_text("OPENAI_API_KEY=" + self.secret)

    def cli(self, *args, error=False):
        result = subprocess.run(
            [sys.executable, "-ISB", str(ROOT / "integrate.py"), "--project", ".", *args],
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertNotIn(self.secret, result.stdout + result.stderr)
        self.assertEqual(result.returncode, 2 if error else 0, result.stdout + result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(self.dotenv.read_text(), "OPENAI_API_KEY=" + self.secret)
        out = json.loads(result.stdout)
        self.assertIs(out["credentials_changed"], False)
        self.assertIs(out["live"], False)
        return out

    def test_one_prompt_clean_interpreter_and_repeat(self):
        (self.root / "other.py").write_bytes(ASYNC.encode())
        (self.root / ".venv").mkdir()
        (self.root / ".venv/bad.py").write_bytes(b"syntax error!")
        (self.root / "unrelated.py").write_text("raise RuntimeError('never import')")
        self.assertEqual(self.cli()["state"], "supported")
        self.assertFalse(self.pkg.exists())
        self.assertEqual(self.source.read_bytes(), SYNC.encode())
        out = self.cli("--apply")
        self.assertEqual((out["state"], out["calls"], out["files"]), ("prepared", 2, 2))
        self.assertNotIn("openai", self.source.read_text())
        self.assertNotIn("OPENAI_API_KEY", (self.root / "other.py").read_text())
        for path in self.pkg.iterdir():
            self.assertNotIn(self.secret.encode(), path.read_bytes())
        stamp = self.source.stat().st_mtime_ns
        self.assertEqual(self.cli("--apply")["state"], "verified")
        self.assertEqual(self.cli("--check")["state"], "verified")
        self.assertEqual(stamp, self.source.stat().st_mtime_ns)
        # Only run the synthetic project that this test owns.
        code = """
import asyncio, os, sys
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0, os.getcwd())
import app, other, gatebykey_runtime as gbk
with patch.dict(os.environ, {}, clear=True):
    try:
        app.ask("sample")
    except RuntimeError as err:
        assert "GBK_APP_HOME" in str(err)
    else:
        raise AssertionError("unbound project must not make a call")
sent = []
def submit(*args, **kwargs):
    sent.append(args[4]["max_tokens"])
    return {"status":"completed","result":{"text":"offline reply"}}
binding = (SimpleNamespace(submit=submit), ({},None,"synthetic",dict(model="sample",max_tokens=12,node="demo")))
with patch.dict(os.environ,GBK_APP_HOME=os.getcwd(),GBK_SDK_DIR=os.getcwd()), patch.object(gbk,"context",return_value=binding):
    assert app.ask("sync") == "offline reply"
    assert asyncio.run(other.ask("async")) == "offline reply"
    assert sent == [12,8]
"""
        subprocess.run([sys.executable, "-ISB", "-c", code], cwd=self.root, timeout=20, check=True)

    def test_unsupported_sibling_aborts_all(self):
        for value in (
            b"from openai import AzureOpenAI",
            b"from openai import OpenAI\na=OpenAI(api_key='literal')",
            SYNC.replace("messages=", "stream=True, messages=").encode(),
            b"value = os.getenv('OPENAI_API_KEY')",
            b"not python " + self.secret.encode(),
        ):
            (self.root / "other.py").write_bytes(value)
            self.assertEqual(self.cli("--apply", error=True)["state"], "review_required")
            self.assertFalse(self.pkg.exists())
            self.assertEqual(self.source.read_bytes(), SYNC.encode())

    def test_custom_field_and_utf8(self):
        self.source.write_bytes(("# Привет\n" + ASYNC.replace("OPENAI_API_KEY", "AI_API_KEY")).encode())
        self.cli("--apply", error=True)
        self.assertEqual(self.cli("--apply", "--key-name", "AI_API_KEY")["state"], "prepared")
        self.assertIn("Привет", self.source.read_text(encoding="utf-8"))

    def test_declines_existing_runtime_and_stale_sources(self):
        self.pkg.mkdir()
        self.cli("--apply", error=True)
        self.pkg.rmdir()
        self.assertEqual(self.cli("--apply")["state"], "prepared")
        original = self.source.read_bytes()
        self.source.write_bytes(original + b"\n")
        self.cli("--check", error=True)
        self.source.write_bytes(original)
        (self.pkg / "_bridge.py").write_text("raise SystemExit('do not run')")
        self.cli("--apply", error=True)
        self.assertEqual(self.source.read_bytes(), original)

    def test_no_project_import_or_dotenv_read(self):
        seen = []
        real_read = integrate.read

        def observe(path, *args):
            seen.append(path.name)
            return real_read(path, *args)

        with patch.object(integrate, "read", observe):
            integrate.integrate(self.root, "OPENAI_API_KEY", apply=True)
        self.assertNotIn(".env", seen)

    def test_interrupted_write_rolls_back(self):
        other = self.root / "other.py"
        other.write_bytes(ASYNC.encode())
        original = worker.write

        def interrupt(path, *args):
            if path == other:
                raise OSError("disk full")
            original(path, *args)

        with patch.object(worker, "write", interrupt), self.assertRaises(OSError):
            integrate.integrate(self.root, "OPENAI_API_KEY", apply=True)
        self.assertFalse(self.pkg.exists())
        self.assertEqual(self.source.read_bytes(), SYNC.encode())
        self.assertEqual(other.read_bytes(), ASYNC.encode())

    @unittest.skipUnless(os.name == "posix", "uses Unix links")
    def test_links_are_rejected(self):
        link = self.root / "linked.py"
        link.symlink_to(self.source)
        self.cli("--apply", error=True)
        link.unlink()
        os.link(self.source, link)
        self.cli("--apply", error=True)
        self.assertEqual(self.source.read_bytes(), SYNC.encode())

    def test_no_supported_project(self):
        self.source.write_text("print('hello')")
        self.assertEqual(self.cli("--apply", error=True)["reason"], "no_supported_python_chat")
        self.assertFalse(self.pkg.exists())
