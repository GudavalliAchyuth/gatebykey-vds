"""Run once on a self-hosted node, with a locally authorized grant and signer."""

import argparse
import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parent))
from channel import emit, read, require, wait_for


def receive(home, exchange, account, signer, policy, origin, timeout):
    from gate_connector import node, secure, selfhost
    from gate_connector.policy import decode
    from gate_connector.local_policy import check_profile

    account = str(UUID(account))
    config = node.base_config(home)
    key = node.private(home / "node.key")
    require(config["node"] == key.verify_key.encode().hex() and account not in config["accounts"])
    local = decode(read(policy).decode("utf-8"))
    require(local["operation"] == "chat" and local["origin"] == origin and "signer" not in local)
    check_profile(dict(local, signer=signer))
    inbox, receipt = exchange / "envelope.json", exchange / "receipt.json"
    require(not receipt.exists())
    wait_for(inbox, timeout)
    packet = decode(read(inbox).decode("ascii"))
    data = secure.verify(signer, "migration-v1", packet)
    require(
        set(data) == {"project", "account", "node", "model", "max_tokens", "origin", "box", "expires", "id"}
    )
    require(
        data["account"] == account and data["project"] == config["project"] and data["node"] == config["node"]
    )
    require(
        data["origin"] == origin
        and data["model"] in local["models"]
        and type(data["max_tokens"]) is int
        and 0 < data["max_tokens"] <= local["max_tokens"]
    )
    require(type(data["expires"]) is int and time.time() < data["expires"] <= time.time() + 600)
    require(str(UUID(data["id"])) == data["id"])
    box = bytes.fromhex(data["box"])
    require(64 < len(box) < 16384)
    with tempfile.TemporaryDirectory(dir=home) as tmp:
        sealed = Path(tmp) / "incoming.box"
        approved = Path(tmp) / "approved.json"
        node.write(sealed, box)
        node.write(approved, secure.encode(local))
        args = SimpleNamespace(
            account=account, signer=signer, policy=approved, sealed=sealed, allow_origin=origin
        )
        selfhost.trust(home, key, args)
    require(node.base_config(home)["accounts"][account] == dict(local, signer=signer))
    # New nodes re-seal the imported credentials with the local destination binding.
    installed = (home / (account + ".box")).read_bytes()
    if installed != box:
        from gate_connector.provider_catalog import binding
        expected = secure.open_credentials(key, box)
        require(secure.open_credentials(key, installed) == dict(expected, binding=binding(dict(local, signer=signer))))
    emit(
        receipt,
        secure.sign(
            key, "migration-receipt-v1", dict(account=account, id=data["id"], envelope=secure.digest(packet))
        ),
        new=True,
    )


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("node-code", "home", "exchange", "policy"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("account", "signer", "origin"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--timeout", type=int, default=600)
    opts = vars(parser.parse_args())
    try:
        code = opts.pop("node_code")
        require(code.is_absolute() and (code / "gate_connector/node.py").is_file())
        sys.path.insert(0, str(code))
        receive(**opts)
        print("Grant installed. Check the node and refresh your independent grant digest.")
    except Exception:
        sys.exit("Import incomplete. Inspect the grant locally before attempting a new import.")
