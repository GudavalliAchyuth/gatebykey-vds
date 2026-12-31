"""Off-node Core client for generation-v1. No provider credential or service token."""

import argparse
import os
from pathlib import Path
import re
import resource
import sys
import time
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate_connector import media, node, secure
from gate_connector.policy import require


def draft(binding, request, quote):
    require(
        set(request)
        in (
            {"type", "model", "prompt"},
            {"type", "model", "prompt", "duration_seconds"},
        )
    )
    return dict(
        account=binding["account"],
        node=binding["node"],
        request=dict(request, action="generate"),
        quote=quote,
    )


def review(plan, signer, confirm):
    require(set(plan) == {"account", "node", "request", "quote"})
    from uuid import UUID

    require(
        str(UUID(plan["account"])) == plan["account"]
        and re.fullmatch(r"[a-f0-9]{64}", plan["node"])
    )
    req = plan["request"]
    require(req["action"] == "generate")
    media.validate(
        dict(req, approval=None),
        {"models": {req["type"]: req["model"]}, "limit": 1},
        {},
    )
    require(
        req["type"] in ("image", "video")
        and re.fullmatch(media.MODEL, req["model"])
        and req["model"].lower() != "auto"
    )
    quote = plan["quote"]
    require(
        set(quote) == {"credits", "usd", "affordable"} and quote["affordable"] is True
    )
    require(
        type(quote["credits"]) is int
        and quote["credits"] > 0
        and type(quote["usd"]) in (int, float)
        and 0 < quote["usd"] < 1e8
    )
    ref = uuid4().hex
    require(confirm(plan, ref))
    data = media.approval(
        plan["account"], plan["node"], ref, req, quote, int(time.time()) + 120
    )
    approved = secure.sign(signer, "gbk-media-approval-v1", data)
    return dict(order=ref, body=dict(req, approval=approved))


def interactive(plan, ref):
    # Owner input must come from the controlling terminal, never from the application pipe.
    with (
        open("/dev/tty", "w", encoding="utf-8") as tty,
        open("/dev/tty", "r", encoding="utf-8") as source,
    ):
        require(tty.isatty())
        tty.write(secure.encode(plan).decode() + "\n")
        tty.write(
            "Check project, model and prompt. Estimated "
            + str(plan["quote"]["credits"])
            + " credits (USD "
            + str(plan["quote"]["usd"])
            + "). The provider sets the final charge. Type APPROVE "
            + ref[:8]
            + " to sign once.\n"
        )
        tty.flush()
        return source.readline().strip() == "APPROVE " + ref[:8]


def packet(binding, body, key, order=None):
    if body["action"] == "generate":
        require(type(order) is str and order == body["approval"]["data"]["ref"])
    else:
        require(order is None)
    route = {k: binding[k] for k in ("account", "node", "project", "tenant")}
    route.update(
        operation="media", id=order or uuid4().hex, expires_at=int(time.time()) + 90
    )
    box = secure.sealed_field(binding["node"], "request", dict(route=route, input=body))
    data = dict(route, input={"sealed": box})
    return dict(approval=secure.sign(key, "intent", data), job=secure.sealed_job(data))


def result(binding, sent, reply, key):
    signed = secure.verify(binding["node"], "reply", reply)
    require(signed["approval"] == secure.digest(sent["approval"]))
    received = signed["result"]
    require(received["status"] == "completed")
    opened = secure.open_credentials(key, secure.check_field(received["sealed"]))
    require(
        opened["format"] == secure.CHAT_FORMAT
        and opened["kind"] == "response"
        and opened["approval"] == signed["approval"]
    )
    return opened["result"]


def main():
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("new-key", "approve", "seal", "open"))
    parser.add_argument("key", type=Path)
    args = parser.parse_args()
    require(sys.flags.isolated and sys.dont_write_bytecode)
    if args.action == "new-key":
        require(not args.key.parent.stat().st_mode & 0o077)
        node.identity(args.key.parent, args.key.name)
        return
    key = node.private(args.key)
    raw = sys.stdin.buffer.read(196609)
    require(len(raw) <= 196608)
    envelope = secure.decode(raw.decode())
    if args.action == "approve":
        value = review(envelope, key, interactive)
    elif args.action == "seal":
        value = packet(
            envelope["binding"], envelope["body"], key, envelope.get("order")
        )
    else:
        value = result(envelope["binding"], envelope["sent"], envelope["reply"], key)
    sys.stdout.buffer.write(secure.encode(value) + b"\n")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit(
            "Request refused or unconfirmed. Verify the provider job before any retry."
        ) from None
