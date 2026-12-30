"""Restricted Python chat adapter for the application host. No provider SDK or direct fallback."""

import asyncio
import importlib.util
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

path = Path(__file__).resolve().parents[1] / "mcp" / "server.py"
spec = importlib.util.spec_from_file_location("_gatebykey_bridge", path)
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


def context(home, sdk_root):
    sdk = bridge.load_sdk(sdk_root)
    return sdk, bridge.Bridge(home, sdk).settings()


def request(ctx, *, model, messages, max_tokens):
    sdk, (config, signer, token, policy) = ctx
    if not (
        model == policy["model"]
        and type(max_tokens) is int
        and 0 < max_tokens <= policy["max_tokens"]
        and type(messages) is list
        and 0 < len(messages) <= 64
        and all(
            type(m) is dict
            and set(m) == {"role", "content"}
            and m["role"] in ("system", "user", "assistant")
            and type(m["content"]) is str
            for m in messages
        )
    ):
        raise ValueError("Outside GateByKey chat policy")
    ref = uuid4().hex
    try:
        answer = sdk.submit(
            config,
            signer,
            token,
            ref,
            dict(model=model, messages=messages, max_tokens=max_tokens),
            trusted_node=policy["node"],
        )
        state = answer["status"]
        if state == "completed":
            payload = answer["result"]
            text = payload["text"]
            usage = payload.get("usage", {})
            if isinstance(text, str) and token not in text:
                message = SimpleNamespace(role="assistant", content=text)
                return SimpleNamespace(
                    id=ref,
                    model=model,
                    choices=[SimpleNamespace(message=message)],
                    usage=SimpleNamespace(**usage),
                )
        if state not in {"quota_exhausted", "denied", "unavailable"}:
            state = "unknown"
    except Exception:
        state = "unknown"
    raise RuntimeError(f"GateByKey {state}, ref {ref}. Check the journal before retrying.")


def send(**kwargs):
    return request(context(Path(os.environ["GBK_APP_HOME"]), Path(os.environ["GBK_SDK_DIR"])), **kwargs)


class OpenAI:
    def __init__(self):
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=send))


class AsyncOpenAI:
    def __init__(self):
        async def create(**kwargs):
            return await asyncio.to_thread(send, **kwargs)

        self.chat = SimpleNamespace(completions=SimpleNamespace(create=create))
