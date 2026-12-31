"""Free cloud sandbox. Synthetic credentials and simulated calls only."""

import argparse
import ast
import hashlib
import json
import os
import re
import secrets
import sys
import time
from urllib.error import HTTPError
from pathlib import Path
from uuid import UUID, uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connect
import owner
import resource
from connect import app, need, Review, runtime
from channel import emit, read, write

BASE = runtime.bridge.CLOUD_BASE
FIELD = "OPENAI_API_KEY"


def rpc(sdk, action, config, key, token, **extra):
    fields = dict(
        account=config["account"],
        node=config["node"],
        expires=int(time.time()) + 90,
        **extra,
    )
    packet = sdk.sign(key, "gbk-cloud-" + action + "-v1", fields)
    reply = runtime.bridge.cloud_call(sdk, action, packet, token)
    data = sdk.verify(config["node"], "gbk-cloud-" + action + "-receipt-v1", reply)
    need(
        data["node"] == config["node"] and data["request"] == sdk.digest(packet),
        "wrong_receipt",
    )
    return data


def storage(ctx):
    from gate_connector.secure import open_credentials

    sdk, (config, key, token, _) = ctx
    nonce = dict(account=config["account"], nonce=secrets.token_hex(32))
    result = rpc(
        sdk,
        "check",
        config,
        key,
        token,
        challenge=sdk.seal(config["node"], nonce).hex(),
    )
    need(
        result["status"] == "active"
        and open_credentials(key, bytes.fromhex(result["proof"])) == nonce,
        "storage_check_failed",
    )


def revoke(ctx):
    sdk, (config, key, token, _) = ctx
    need(
        rpc(sdk, "revoke", config, key, token)["status"] == "revoked",
        "check_revocation",
    )


def archive():
    return runtime.bridge.cloud_exchange()


def provision(args, root, home, index):
    need(
        1 <= args.max_tokens <= 4096
        and (args.max_calls is None or 2 <= args.max_calls <= 5000),
        "invalid_limits",
    )
    snapshot, plan = connect.inspect(root, FIELD, args.max_tokens)
    need(snapshot[0] and not snapshot[2], "fresh_test_copy_required")
    for _, before, _, _ in snapshot[0]:
        need(
            not any(
                isinstance(n, ast.keyword) and n.arg == "base_url"
                for n in ast.walk(ast.parse(before.decode()))
            ),
            "custom_provider_review_required",
        )
    need(re.fullmatch(r"[a-zA-Z0-9_.:-]{1,120}", plan["model"]), "unsupported_model")
    owner.authority()
    need(bool(os.environ.get("DISPLAY")), "owner_desktop_required")
    sdk = connect.load(home, install=True, pinned_archive=archive())
    key = sdk.SigningKey.generate()
    temporary = sdk.SigningKey.generate()
    signer = key.verify_key.encode().hex()
    project, account = str(uuid4()), str(uuid4())
    token = secrets.token_urlsafe(32)
    write(home / "app.key", key.encode(), new=True)
    data = dict(
        signer=signer,
        pairing=temporary.verify_key.encode().hex(),
        project=project,
        account=account,
        node=args.anchor,
        provider="simulator",
        expires=int(time.time()) + 90,
        model=plan["model"],
        max_tokens=args.max_tokens,
        max_calls=args.max_calls,
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
    )
    packet = sdk.sign(key, "gbk-cloud-register-v1", data)
    try:
        answer = runtime.bridge.cloud_call(sdk, "register", packet)
    except HTTPError as exc:
        if exc.code == 409:
            raise Review("cloud_free_registration_paused") from None
        if exc.code == 429:
            raise Review("beta_full_or_rate_limited_try_later") from None
        raise Review("sandbox_registration_unconfirmed") from None
    except Exception:
        raise Review("sandbox_registration_unconfirmed") from None
    allocation = sdk.verify(args.anchor, "gbk-cloud-allocation-v1", answer)
    receipt = allocation["receipt"]
    node = receipt["data"]["node"]
    proof = sdk.verify(node, "gbk-cloud-register-receipt-v1", receipt)
    need(
        allocation["request"] == proof["request"] == sdk.digest(packet)
        and node not in (signer, args.anchor)
        and proof["status"] == "pending"
        and proof["tenant"] == "cloud-" + project
        and proof["account"] == account
        and proof["project"] == project,
        "wrong_cloud_binding",
    )
    secret = owner.pairing(sdk, temporary, proof, packet)
    del temporary
    config = dict(
        url=BASE,
        tier="cloud-sandbox",
        project=project,
        tenant=proof["tenant"],
        account=account,
        operation="chat",
        node=node,
    )
    policy = {k: config[k] for k in runtime.bridge.ROUTE}
    policy.update(model=plan["model"], max_tokens=args.max_tokens)
    emit(home / "client.json", config, mode=0o600, new=True)
    emit(
        home / "binding.json",
        dict(project_key=token, policy=policy),
        mode=0o600,
        new=True,
    )
    ctx = runtime.context(home, home / "sdk")
    emit(index, dict(binding=home.name, anchor=args.anchor), mode=0o600, new=True)
    try:
        until = owner.confirm(ctx, "activate", runtime.bridge, secret)
        del secret
        storage(ctx)
        reply = runtime.request(
            ctx,
            model=plan["model"],
            max_tokens=min(8, args.max_tokens),
            messages=[{"role": "user", "content": "Synthetic check"}],
        )
        need(reply.choices[0].message.content == "GBK_CLOUD_TEST_OK", "fixture_failed")
        connect.activate(root, home, dict(key_name=FIELD), snapshot, lambda: None)
    except (Exception, KeyboardInterrupt) as error:
        try:
            revoke(ctx)
        except Exception:
            raise Review("revocation_unconfirmed_use_revoke") from None
        index.unlink()
        if isinstance(error, Review) and str(error) == "owner_confirmation_failed":
            raise Review("owner_confirmation_failed_binding_revoked") from None
        raise Review("sandbox_check_failed_binding_revoked") from None
    return dict(
        state="connected",
        registered=True,
        client_encrypted=True,
        authenticator="confirmed",
        valid_until=until,
        daily_confirmation=until is not None,
        lifetime_limit=args.max_calls,
        provider="simulator",
        test_probe="passed",
        files=plan["files"],
        calls=plan["calls"],
    )


def locked(args, root):
    data = Path.home() / ".gatebykey"
    need(
        not root.is_relative_to(data) and not data.is_relative_to(root),
        "separate_home_required",
    )
    directory = connect.private(connect.private(data) / "apps")
    index = data / ("cloud-" + hashlib.sha256(os.fsencode(root)).hexdigest() + ".json")
    marker = root / app.PACKAGE / "connection.id"
    if index.exists():
        entry = json.loads(read(index, private=True))
        need(entry["anchor"] == args.anchor, "wrong_cloud")
        name = entry["binding"]
        need(UUID(name).hex == name, "binding_id_invalid")
        home = directory / name
        runtime.bridge.protected(home, directory=True)
        ctx = runtime.context(home, home / "sdk")
        config = ctx[1][0]
        need(config["tier"] == "cloud-sandbox", "wrong_service")
        if args.action == "revoke":
            revoke(ctx)
            if (
                marker.is_file()
                and not marker.is_symlink()
                and read(marker) == name.encode()
            ):
                marker.unlink()
            index.unlink()
            connect.cleanup(home)
            return dict(state="revoked", source_changed=False)
        need(read(marker) == name.encode(), "interrupted_setup_review_or_revoke")
        app.integrate(root, FIELD, check=True)
        if args.action in ("rotate", "renew", "daily-on", "daily-off"):
            daily = {"daily-on": True, "daily-off": False}.get(args.action)
            until = owner.confirm(
                ctx,
                "renew" if daily is not None else args.action,
                runtime.bridge,
                daily=daily,
            )
            storage(ctx)
            return dict(
                state="approved",
                operation=args.action,
                authenticator="confirmed",
                valid_until=until,
                daily_confirmation=until is not None,
                storage="verified",
            )
        storage(ctx)
        return dict(
            state="already_configured",
            storage="verified",
            provider="simulator",
            test_probe="not_requested",
        )
    need(args.action == "register", "missing_registration")
    need(not marker.exists() and not marker.is_symlink(), "existing_binding")
    home = directory / uuid4().hex
    home.mkdir(mode=0o700)
    try:
        return provision(args, root, home, index)
    except Exception:
        if not index.exists():
            connect.cleanup(home)
        raise


def run(args):
    need(
        os.name == "posix"
        and sys.version_info >= (3, 12)
        and sys.flags.isolated
        and sys.dont_write_bytecode,
        "run_posix_python_3_12_with_-IB",
    )
    args.anchor = Path(__file__).resolve().with_name("cloud.pub").read_text().strip()
    need(re.fullmatch("[0-9a-f]{64}", args.anchor), "trusted_router_pin_required")
    if args.action == "register":
        need(
            not any(
                os.environ.get(k)
                for k in (
                    "OPENAI_API_KEY",
                    "OPENAI_BASE_URL",
                    "AZURE_OPENAI_ENDPOINT",
                    "OPENAI_API_BASE",
                )
            ),
            "use_clean_test_environment",
        )
        need(not any(Path.cwd().glob(".env*")), "source_only_test_project_required")
    need(
        not any(
            os.environ.get(k) for k in ("GBK_APP_HOME", "GBK_SDK_DIR", "GBK_TRANSPORT")
        ),
        "existing_runtime_configuration",
    )
    import fcntl

    root = Path.cwd().resolve()
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return locked(args, root)
    finally:
        os.close(fd)


def main():
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "action",
        choices=(
            "register",
            "check",
            "revoke",
            "rotate",
            "renew",
            "daily-on",
            "daily-off",
        ),
    )
    cli.add_argument("--max-tokens", type=int, default=1024)
    cli.add_argument(
        "--max-calls",
        type=int,
        help="Optional lifetime limit, 2–5000 calls including the probe. Default is rolling limits only.",
    )
    try:
        result = run(cli.parse_args())
    except Review as exc:
        result = dict(state="review_required", reason=str(exc))
    except Exception:
        result = dict(
            state="review_required",
            reason="check_private_files_service_and_permissions",
        )
    print(json.dumps(result))
    return 2 if result["state"] == "review_required" else 0


if __name__ == "__main__":
    sys.exit(main())
