"""One-shot live activation for a stopped Python text chat checkout on the application host."""

import argparse
import ast
import hashlib
import http.client
import io
import json
import os
import re
import sys
import time
import warnings
from pathlib import Path
from uuid import UUID, uuid4
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import integrate as app  # noqa: E402
from channel import emit, read, write  # noqa: E402
from integrate import Review, need, runtime  # noqa: E402

BASE = "https://gatebykey.com"
SDK_HASH = "c7d87e836c0264bd77949dd9761006ed75c37600ea0e8cfbb3260e4cbd90f249"
SDK_FILES = (
    "__init__.py",
    "selfhost.py",
    "executor.py",
    "policy.py",
    "secure.py",
    "signing.py",
    "ledger.py",
    "diagnostics.py",
    "LICENSE",
)


def download():
    conn = http.client.HTTPSConnection("gatebykey.com", timeout=15)
    try:
        conn.request("GET", "/connect/sdk.zip")
        with conn.getresponse() as response:
            need(response.status == 200, "connect_service_unavailable")
            return response.read(500001)
    finally:
        conn.close()


def load(home, install=False, *, pinned_archive=None):
    sdk = home / "sdk"
    folder = sdk / "gate_connector"
    if install:
        data = download() if pinned_archive is None else pinned_archive
        need(hashlib.sha256(data).hexdigest() == SDK_HASH, "sdk_version_mismatch")
        if pinned_archive is not None:
            sdk.mkdir(mode=0o700)
            write(sdk / "cloud.zip", data, new=True)
            return runtime.bridge.load_sdk(sdk, cloud=True)
        folder.mkdir(parents=True, mode=0o700)
        with ZipFile(io.BytesIO(data)) as archive:
            for name in SDK_FILES:
                write(folder / name, archive.read("gate_connector/" + name), new=True)
    # Verify the on-disk files before importing the SDK in a later command.
    from zipfile import ZipInfo

    stream = io.BytesIO()
    with ZipFile(stream, "w") as archive:
        for name in SDK_FILES:
            info = ZipInfo("gate_connector/" + name)
            info.create_system = 3
            archive.writestr(info, read(folder / name, private=True))
    need(hashlib.sha256(stream.getvalue()).hexdigest() == SDK_HASH, "sdk_changed")
    return runtime.bridge.load_sdk(sdk)


def inspect(root, key_name, maximum):
    result = app.integrate(root, key_name)
    edits, _, ready = snapshot = app.snapshot(root, key_name)
    sources = ready or [(p, before) for p, before, _, _ in edits]
    models = set()
    count = 0
    for _, raw in sources:
        for n in ast.walk(ast.parse(raw.decode())):
            if not isinstance(n, ast.Call) or not ast.unparse(n.func).endswith(".chat.completions.create"):
                continue
            args = {k.arg: k.value for k in n.keywords}
            model = args.get("model")
            need(
                isinstance(model, ast.Constant)
                and type(model.value) is str
                and re.fullmatch(r"[a-zA-Z0-9_./:@+-]{1,160}", model.value),
                "literal_model_required",
            )
            models.add(model.value)
            if "max_tokens" in args:
                cap = args["max_tokens"]
                need(
                    isinstance(cap, ast.Constant) and type(cap.value) is int and 1 <= cap.value <= maximum,
                    "check_token_limit",
                )
            count += 1
    need(len(models) == 1 and count == result["calls"], "one_static_model_required")
    fingerprint = hashlib.sha256(json.dumps(app.fingerprint(root, sources)).encode()).hexdigest()
    return snapshot, dict(model=models.pop(), fingerprint=fingerprint, files=len(sources), calls=count)


def private(folder):
    folder.mkdir(mode=0o700, exist_ok=True)
    runtime.bridge.protected(folder, directory=True)
    need(folder.resolve() == folder, "private_directory_required")
    return folder


def message(sdk, home, action, **fields):
    key = sdk.private(home / "app.key")
    packet = sdk.sign(key, "connect-app-v1", dict(action=action, counter=time.time_ns(), **fields))
    return packet, sdk.call(BASE, "connect", packet)


def begin(root, args, index, home):
    need(1 <= args.max_tokens <= 32768 and 2 <= args.max_calls <= 100000, "invalid_limits")
    need(
        (args.mode == "rented" and not args.node)
        or (args.mode == "studio" and re.fullmatch("[0-9a-f]{64}", args.node)),
        "studio_public_pin_required",
    )
    _, plan = inspect(root, args.key_name, args.max_tokens)
    sdk = load(home, install=True)
    key = sdk.SigningKey.generate()
    write(home / "app.key", key.encode(), new=True)
    intent = dict(
        mode=args.mode,
        model=plan["model"],
        max_tokens=args.max_tokens,
        max_calls=args.max_calls,
        node=args.node,
        signer=key.verify_key.encode().hex(),
    )
    packet, reply = message(sdk, home, "start", **intent)
    code = sdk.digest(packet)[:12].upper()
    need(reply == {"code": code, "state": "pending"}, "invalid_response")
    state = dict(binding=home.name, code=code, intent=intent, start=packet, plan=plan, key_name=args.key_name)
    emit(index, state, mode=0o600, new=True)
    return dict(
        state="pending",
        url=BASE + "/connect/",
        code=code,
        minutes=15,
        **{k: intent[k] for k in ("mode", "model", "max_tokens", "max_calls")},
    )


def bind(sdk, home, state, reply):
    from gate_connector.secure import open_credentials

    intent, config = state["intent"], reply["config"]
    need(config["url"] == BASE and config["operation"] == "chat", "invalid_route")
    need(intent["mode"] in ("own", "studio", "rented"), "wrong_mode")
    if intent["mode"] != "own":
        need(reply["state"] == "claimed", "not_claimed")
        start = state["start"]
        signer = sdk.private(home / "app.key").verify_key.encode().hex()
        signed = sdk.verify(signer, "connect-app-v1", start)
        need(signer == intent["signer"] and sdk.digest(start)[:12].upper() == state["code"]
             and signed == dict(intent, action="start", counter=signed["counter"]), "wrong_intent")
        need(0 <= time.time_ns() - signed["counter"] <= 900_000_000_000, "expired_request")
    if intent["mode"] in ("studio", "own"):
        need("lease" not in config and config["node"] == intent["node"], "wrong_studio_node" if intent["mode"] == "studio" else "wrong_owner_node")
    else:
        need("lease" in config and sdk.managed_identity(config) == config["node"], "invalid_attestation")
    box = open_credentials(sdk.private(home / "app.key"), bytes.fromhex(reply["box"]))
    need(box["account"] == config["account"] and box["code"] == state["code"], "wrong_binding")
    policy = {k: config[k] for k in runtime.bridge.ROUTE}
    policy.update(model=intent["model"], max_tokens=intent["max_tokens"])
    runtime.bridge.validate_policy(config, policy)
    emit(home / "client.json", config, mode=0o600, new=True)
    emit(home / "binding.json", dict(project_key=box["token"], policy=policy), mode=0o600, new=True)
    return runtime.context(home, home / "sdk")


def activate(root, home, state, snapshot, confirm):
    package, key_name = root / app.PACKAGE, state["key_name"]
    marker = package / "connection.id"
    edits, _, ready = snapshot
    upgraded = []
    installed = marked = False
    try:
        app.integrate(root, key_name, apply=True, expected_snapshot=snapshot)
        installed = bool(edits)
        if ready:
            path = package / "__init__.py"
            previous = read(path)
            current = app.BUNDLE[path.name].read_bytes()
            if previous != current:
                change = (path, previous, current, 0o644)
                app.switch([change])
                upgraded.append(change)
        write(marker, home.name.encode(), mode=0o644, new=True)
        marked = True
        app.integrate(root, key_name, check=True)
        need(read(marker) == home.name.encode(), "binding_changed")
        confirm()
    except Exception:
        if marked and read(marker) == home.name.encode():
            marker.unlink()
        changes = edits if installed else upgraded
        app.switch([(path, new, old, mode) for path, old, new, mode in changes])
        if installed:
            for name in (*app.BUNDLE, "prepared.json"):
                (package / name).unlink()
            package.rmdir()
        raise


def finish(root, home, state, sdk, wait):
    intent, code = state["intent"], state["code"]
    snapshot, plan = inspect(root, state["key_name"], intent["max_tokens"])
    need(plan == state["plan"], "source_changed")
    deadline = time.monotonic() + wait
    while True:
        _, reply = message(sdk, home, "poll", code=code)
        status = reply["state"]
        if status == "claimed":
            break
        need(status in ("approved", "pending"), "approval_denied_or_closed")
        if time.monotonic() >= deadline:
            return dict(state=status, code=code, url=BASE + "/connect/")
        time.sleep(3)
    ctx = bind(sdk, home, state, reply)
    try:
        result = runtime.request(
            ctx,
            model=intent["model"],
            max_tokens=min(8, intent["max_tokens"]),
            messages=[{"role": "user", "content": "Reply OK."}],
        )
        need(result.choices[0].message.content.strip(), "empty_probe_response")
    except Exception:
        raise Review("probe_failed_check_journal_before_retry") from None

    def confirm():
        _, response = message(sdk, home, "finish", code=code, ref=result.id)
        need(response["state"] == "connected", "confirmation_failed")

    activate(root, home, state, snapshot, confirm)
    return dict(
        state="connected",
        mode=intent["mode"],
        probe="passed",
        request_id=result.id,
        files=plan["files"],
        calls=plan["calls"],
    )


def cleanup(home):
    # Never recursively remove a user-controlled directory.
    folder = home / "sdk" / "gate_connector"
    for name in SDK_FILES:
        (folder / name).unlink(missing_ok=True)
    (home / "sdk" / "cloud.zip").unlink(missing_ok=True)
    for name in ("app.key", "binding.json", "client.json"):
        (home / name).unlink(missing_ok=True)
    for path in (folder, home / "sdk", home):
        if path.exists():
            path.rmdir()


def run(args):
    need(
        os.name == "posix"
        and sys.version_info >= (3, 12)
        and sys.flags.isolated
        and sys.dont_write_bytecode,
        "run_posix_python_3_12_with_-IB",
    )
    need(
        not any(os.environ.get(k) for k in ("GBK_APP_HOME", "GBK_SDK_DIR", "GBK_TRANSPORT")),
        "existing_runtime_configuration",
    )
    import fcntl

    need(args.project.is_dir() and not args.project.is_symlink(), "invalid_project")
    root = args.project.resolve()
    # Serialize start, finish and cancel for this checkout, including the probe.
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Review("connection_in_progress") from None
        return locked(args, root)
    finally:
        os.close(fd)


def cancel_pending(sdk, home, state, index, *, confirmed=False):
    # Persist before making a fallible call. Never repeat a probe after an ambiguous outcome.
    state["cleanup_pending"] = True
    emit(index, state, mode=0o600)
    if not confirmed:
        try:
            _, response = message(sdk, home, "cancel", code=state["code"])
            need(response == {"state": "cancelled"}, "unexpected_cancel_reply")
        except Exception:
            raise Review("cancel_unconfirmed_check_grant_and_journal_in_dashboard") from None
    cleanup(home)
    index.unlink()


def locked(args, root):
    data = Path.home() / ".gatebykey"
    need(not data.is_relative_to(root) and not root.is_relative_to(data), "separate_home_required")
    apps = private(private(data) / "apps")
    index = data / (hashlib.sha256(os.fsencode(root)).hexdigest() + ".json")
    package = root / app.PACKAGE
    need(not package.is_symlink() and package.resolve() == package, "runtime_collision")
    marker = package / "connection.id"
    if marker.is_file() or marker.is_symlink():
        binding = read(marker).decode("ascii")
        need(UUID(binding).hex == binding, "invalid_binding")
        home = apps / binding
        saved = json.loads(read(marker.parent / "prepared.json"))
        app.integrate(root, saved["key_name"], check=True)
        runtime.bridge.protected(home, directory=True)
        load(home)
        runtime.context(home, home / "sdk")
        need(args.action != "cancel", "revoke_in_dashboard")
        return {"state": "already_configured", "local_check": "passed"}
    if args.action == "start":
        need(not index.exists(), "request_already_pending")
        home = apps / uuid4().hex
        home.mkdir(mode=0o700)
        try:
            return begin(root, args, index, home)
        except Exception:
            cleanup(home)
            raise
    need(index.exists(), "no_pending_request")
    state = json.loads(read(index, private=True))
    need(UUID(state["binding"]).hex == state["binding"], "invalid_binding")
    home = apps / state["binding"]
    runtime.bridge.protected(home, directory=True)
    sdk = load(home)
    if args.action == "finish":
        need(not state.get("cleanup_pending"), "cancel_pending_check_journal")
        try:
            result = finish(root, home, state, sdk, args.wait)
        except Exception:
            cancel_pending(sdk, home, state, index)
            raise
        if result["state"] == "connected":
            index.unlink()
        return result
    cancel_pending(sdk, home, state, index, confirmed=args.confirmed_revoked)
    return dict(state="local_state_removed" if args.confirmed_revoked else "cancelled")


def main():
    os.umask(0o077)
    warnings.simplefilter("error", SyntaxWarning)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project", type=Path, default=Path.cwd())
    actions = cli.add_subparsers(dest="action", required=True)
    start = actions.add_parser("start")
    start.add_argument("--mode", required=True, choices=["studio", "rented"])
    start.add_argument("--node", default="", help="Studio public Ed25519 pin from the operator")
    start.add_argument("--key-name", default="OPENAI_API_KEY")
    start.add_argument("--max-tokens", type=int, default=1024)
    start.add_argument("--max-calls", type=int, default=100)
    actions.add_parser("finish").add_argument(
        "--wait", type=int, default=45, choices=range(0, 901), metavar="SECONDS"
    )
    actions.add_parser("cancel").add_argument(
        "--confirmed-revoked", action="store_true",
        help="Local cleanup only, after independently verifying revocation and checking the journal",
    )
    try:
        result = run(cli.parse_args())
    except Review as exc:
        result = dict(state="review_required", reason=str(exc))
    except ModuleNotFoundError:
        result = dict(state="review_required", reason="check_pynacl_and_sdk")
    except Exception:
        result = dict(state="review_required", reason="check_connection_and_private_state")
    print(json.dumps(result))
    return 2 if result["state"] == "review_required" else 0


if __name__ == "__main__":
    sys.exit(main())
