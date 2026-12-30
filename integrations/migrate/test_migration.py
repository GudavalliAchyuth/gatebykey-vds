"""Offline checks with disposable credentials. Never open a network connection."""

import asyncio
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from gate_connector import node, secure
import agent
import channel
import gatebykey_runtime as runtime
import receive
from rewrite import adapt
import worker

SOURCE = b"""from openai import AsyncOpenAI
client = AsyncOpenAI(api_key=settings.ai_api_key, base_url=settings.base_url.rstrip('/'))
async def answer(text):
    reply = await client.chat.completions.create(model='test-chat',messages=[{'role':'user','content':text}],max_tokens=12)
    return reply.choices[0].message.content
"""
NAME = "AI_API_KEY"


class Temp(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name).resolve()


class Safety(Temp):
    def test_stdio_accepts_only_the_empty_trigger(self):
        try:
            from mcp import ClientSession, StdioServerParameters
            from mcp.client.stdio import stdio_client
        except ImportError:
            self.skipTest("Install integrations/mcp/requirements.txt for the stdio check")

        async def exercise():
            params = StdioServerParameters(
                command=sys.executable, args=["-IB", agent.__file__, "--slot", str(self.d)]
            )
            async with stdio_client(params) as (reader, writer):
                async with ClientSession(reader, writer) as session:
                    await session.initialize()
                    tools = (await session.list_tools()).tools
                    self.assertEqual([tool.name for tool in tools], [agent.TOOL])
                    self.assertFalse(tools[0].inputSchema["additionalProperties"])
                    channel.emit(self.d / "status.json", {"state": "armed"})
                    for args in ({"source": "other"}, {"origin": "elsewhere"}, {"model": "other"}):
                        result = await session.call_tool(agent.TOOL, args)
                        self.assertTrue(result.isError)
                        self.assertEqual(json.loads(result.content[0].text), {"state": "invalid_request"})
                    self.assertFalse((self.d / "start").exists())

                    async def finish():
                        await asyncio.to_thread(channel.wait_for, self.d / "start", 5)
                        self.assertEqual(channel.read(self.d / "start"), b"migrate-v1")
                        channel.emit(
                            self.d / "status.json",
                            dict(state="migrated", files=2, calls=3, source_retained=False, extra="private"),
                        )

                    result, _ = await asyncio.wait_for(
                        asyncio.gather(session.call_tool(agent.TOOL, {}), finish()), 12
                    )
                    self.assertFalse(result.isError)
                    self.assertEqual(
                        json.loads(result.content[0].text),
                        dict(state="migrated", files=2, calls=3, source_retained=False),
                    )

        asyncio.run(exercise())

    def test_async_sync_and_utf8(self):
        for src in (
            SOURCE,
            SOURCE.replace(b"AsyncOpenAI", b"OpenAI").replace(b"async ", b"").replace(b"await ", b""),
        ):
            new, count = adapt(("title='Привет'; ".encode() + src).replace(b"\n", b"\r\n"), NAME)
            self.assertEqual(count, 1)
            self.assertIn(b"from gatebykey_runtime import ", new)
            self.assertNotIn(b"ai_api_key", new)
            self.assertNotIn(b"base_url", new)
            with self.assertRaises(ValueError):
                adapt(new, NAME)

    def test_reject_broader_access(self):
        for src in (
            SOURCE.replace(b"settings.ai_api_key", b"'never-accept-a-literal'"),
            SOURCE.replace(b"settings.ai_api_key", b"settings.other_key"),
            SOURCE.replace(b"max_tokens=12", b"**options"),
            SOURCE.replace(b"max_tokens=12", b"max_tokens=12,stream=True"),
            SOURCE.replace(b"max_tokens=12", b"max_tokens=12,tools=[]"),
            SOURCE + b"import openai\n",
            SOURCE + b"other=client\n",
            SOURCE + b"from openai.submodule import x\n",
            SOURCE + b"other = os.getenv('AI_API_KEY', '')\n",
            SOURCE + b"other = settings.ai_api_key\n",
        ):
            with self.assertRaises(ValueError):
                adapt(src, NAME)

    def test_policy_pins_constants(self):
        for policy in [dict(model="other", max_tokens=32), dict(model="test-chat", max_tokens=10)]:
            with self.assertRaises(ValueError):
                adapt(SOURCE, NAME, policy)

    def test_dotenv(self):
        secret = secrets.token_urlsafe(34).encode()
        raw = b"# keep\r\nexport AI_API_KEY='" + secret + b"'\r\nNO_CHANGE=1\r\n"
        value, kept = worker.secret_field(raw, NAME, True)
        self.assertTrue(value.encode() == secret)
        self.assertEqual(kept, b"# keep\r\nNO_CHANGE=1\r\n")
        for bad in (raw + raw, raw + b"OTHER=" + secret, b"OTHER=" + secret, b"AI_API_KEY=$OTHER"):
            with self.assertRaises(ValueError):
                worker.secret_field(bad, NAME, True)

    def test_trigger_only_and_filtered_status(self):
        self.assertEqual(asyncio.run(agent.trigger(self.d)), dict(state="not_armed"))
        self.assertFalse((self.d / "start").exists())
        channel.emit(self.d / "status.json", dict(state="armed", secret="redacted"))
        for _ in range(2):
            self.assertEqual(asyncio.run(agent.trigger(self.d, seconds=0)), dict(state="pending"))
        self.assertEqual(channel.read(self.d / "start"), b"migrate-v1")
        channel.emit(
            self.d / "status.json",
            dict(state="migrated", files=1, calls=1, source_retained=False, secret="redacted"),
        )
        self.assertNotIn("secret", agent.status(self.d))
        channel.emit(
            self.d / "status.json", dict(state="migrated", files=True, calls=1, source_retained=False)
        )
        self.assertEqual(agent.status(self.d), dict(state="not_armed"))
        for client in ("claude", "codex", "openclaw"):
            frag = agent.fragment(self.d, client)
            self.assertIn("gbk_migration", frag)
            self.assertNotIn("binding.json", frag)

    def test_runtime_policy_and_transport_error(self):
        fake = Mock()
        token = secrets.token_urlsafe(34)
        ctx = (fake, ({}, None, token, dict(node="test", model="test-chat", max_tokens=30)))
        good = dict(model="test-chat", max_tokens=12, messages=[dict(role="user", content="ok")])
        for bad in [
            dict(model="bad"),
            dict(max_tokens=True),
            dict(max_tokens=31),
            dict(messages=[]),
            dict(messages=[dict(role="user", content="ok", extra="x")]),
        ]:
            with self.assertRaises(ValueError):
                runtime.request(ctx, **(good | bad))
        fake.submit.assert_not_called()
        fake.submit.side_effect = RuntimeError(token)
        with self.assertRaises(RuntimeError) as err:
            runtime.request(ctx, **good)
        self.assertNotIn(token, str(err.exception))
        self.assertEqual(fake.submit.call_count, 1)

    def test_failed_switch_restores_earlier_modules(self):
        one, two = self.d / "a.py", self.d / "key"
        one.write_bytes(b"old")
        two.write_bytes(b"untouched")
        changes = [(one, b"old", b"new", 0o600), (two, b"untouched", b"", 0o600)]

        def interrupt(path, *args):
            if path == two:
                raise OSError("no space")
            channel.write(path, *args)

        with patch.object(worker, "write", interrupt), self.assertRaises(OSError):
            worker.switch(changes)
        self.assertEqual(one.read_bytes(), b"old")
        self.assertEqual(two.read_bytes(), b"untouched")


@unittest.skipUnless(os.name == "posix", "owner and node require POSIX permissions")
class Transfer(Temp):
    def setUp(self):
        super().setUp()
        d = self.d
        self.opts = o = SimpleNamespace(
            root=d / "src",
            home=d / "app",
            sdk=d / "sdk",
            slot=d / "control",
            exchange=d / "exchange",
            file=None,
            arm=True,
            source=d / "input",
            dotenv=True,
            key_name=NAME,
            allow_probe=True,
            timeout=60,
            origin="https://api.openai.com",
            keep_source=False,
        )
        self.vds = d / "vds"
        for p in (o.root, o.home, o.sdk, o.slot, o.exchange, self.vds):
            p.mkdir(mode=0o700)
        self.secret = secrets.token_urlsafe(34)
        self.before = ("SAFE=yes\nAI_API_KEY=" + self.secret + "\n").encode()
        channel.write(o.source, self.before)
        self.module = o.root / "app.py"
        channel.write(self.module, SOURCE)
        channel.write(o.root / "other.py", b"safe = True\n")
        self.signer = node.SigningKey.generate()
        self.machine = node.SigningKey.generate()
        self.account = str(uuid4())
        self.public = self.machine.verify_key.encode().hex()
        route = dict(tenant="test", node=self.public, project=str(uuid4()), url="https://gatebykey.com")
        self.cfg = dict(route, operation="chat", account=self.account)
        self.policy = dict(node=self.public, model="test-chat", max_tokens=32)
        channel.write(self.vds / "node.key", self.machine.encode())
        channel.emit(self.vds / "node.json", route)
        channel.emit(
            self.vds / "local.json",
            dict(operation="chat", origin=o.origin, models=["test-chat"], max_calls=4, max_tokens=32),
        )
        self.ctx = secure, (self.cfg, self.signer, secrets.token_urlsafe(34), self.policy)
        self.fault = ""
        self.probes = 0
        self.box = self.vds / (self.account + ".box")

    def exchange(self, path, seconds):
        o = self.opts
        if path.name == "start":
            if self.fault == "changed":
                channel.write(o.root / "new.py", b"print(settings.ai_api_key)\n")
            channel.write(path, b"migrate-v1")
            return
        self.assertEqual(path.name, "receipt.json")
        packet = o.exchange / "envelope.json"
        if self.fault in ("expired", "wrong_model", "wrong_account", "tamper"):
            data = json.loads(packet.read_bytes())["data"]
            if self.fault == "wrong_model":
                data.update(model="different")
            elif self.fault == "wrong_account":
                data.update(account=str(uuid4()))
            elif self.fault == "expired":
                data.update(expires=1)
            key = self.machine if self.fault == "tamper" else self.signer
            channel.emit(packet, secure.sign(key, "migration-v1", data))
        receive.receive(
            self.vds,
            o.exchange,
            self.account,
            self.signer.verify_key.encode().hex(),
            self.vds / "local.json",
            o.origin,
            1,
        )
        if self.fault in ("receipt", "wrong_id"):
            data = json.loads(path.read_bytes())["data"]
            key = self.signer
            if self.fault == "wrong_id":
                key = self.machine
                data.update(id=str(uuid4()))
            channel.emit(path, secure.sign(key, "migration-receipt-v1", data))

    def probe(self, ctx, **kwargs):
        self.probes += 1
        self.assertTrue(self.box.exists())
        self.assertTrue(self.opts.source.read_bytes() == self.before)
        self.assertEqual(self.module.read_bytes(), SOURCE)
        self.assertNotIn(self.secret, json.dumps(kwargs))
        if self.fault == "probe":
            raise TimeoutError()

    def migrate(self):
        with (
            patch.object(worker, "context", return_value=self.ctx),
            patch.object(worker, "wait_for", self.exchange),
            patch.object(worker, "request", self.probe),
        ):
            worker.run(self.opts)

    def failed(self, reason):
        self.fault = reason
        with self.assertRaises(Exception):
            self.migrate()
        self.assertTrue(self.opts.source.read_bytes() == self.before)
        self.assertEqual(self.module.read_bytes(), SOURCE)
        self.assertNotEqual(agent.status(self.opts.slot)["state"], "migrated")

    def test_happy_path(self):
        self.migrate()
        self.assertEqual(self.probes, 1)
        self.assertEqual(self.opts.source.read_bytes(), b"SAFE=yes\n")
        self.assertTrue(
            secure.open_credentials(self.machine, self.box.read_bytes())["credentials"]["api_key"]
            == self.secret
        )
        for directory in (self.opts.root, self.opts.slot, self.opts.exchange, self.vds):
            for f in directory.iterdir():
                self.assertTrue(self.secret.encode() not in f.read_bytes())
        self.assertEqual(
            agent.status(self.opts.slot), dict(state="migrated", source_retained=False, files=1, calls=1)
        )
        with self.assertRaises(ValueError):
            self.migrate()
        self.assertEqual(self.probes, 1)

    def test_retain_if_requested(self):
        self.opts.keep_source = True
        self.migrate()
        self.assertTrue(self.opts.source.read_bytes() == self.before)
        self.assertTrue(agent.status(self.opts.slot)["source_retained"])

    def test_scope_and_permissions(self):
        self.opts.source.chmod(0o644)
        self.failed("exposed")
        self.opts.source.chmod(0o600)
        (self.opts.root / "linked.py").symlink_to(self.module)
        self.failed("link")
        self.assertFalse(self.box.exists())
        self.assertFalse((self.opts.slot / "status.json").exists())

    def test_modified_tree_stops_before_transfer(self):
        self.failed("changed")
        self.assertFalse((self.opts.exchange / "envelope.json").exists())

    def test_managed_node_is_excluded(self):
        self.cfg["lease"] = {}
        self.failed("managed")
        self.assertFalse((self.opts.slot / "status.json").exists())

    def test_expired_packet(self):
        self.failed("expired")
        self.assertFalse(self.box.exists())

    def test_unauthorized_model(self):
        self.failed("wrong_model")
        self.assertFalse(self.box.exists())

    def test_wrong_grant(self):
        self.failed("wrong_account")
        self.assertFalse(self.box.exists())

    def test_wrong_signer(self):
        self.failed("tamper")
        self.assertFalse(self.box.exists())

    def test_wrong_receipt_key(self):
        self.failed("receipt")
        self.assertTrue(self.box.exists())
        self.assertEqual(self.probes, 0)

    def test_receipt_from_another_run(self):
        self.failed("wrong_id")
        self.assertTrue(self.box.exists())
        self.assertEqual(self.probes, 0)

    def test_unconfirmed_probe(self):
        self.failed("probe")
        self.assertTrue(self.box.exists())
        self.assertEqual(self.probes, 1)
        self.assertEqual(agent.status(self.opts.slot), dict(state="check_probe"))


if __name__ == "__main__":
    unittest.main()
