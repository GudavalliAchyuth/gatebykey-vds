"""Trusted owner process. Run on a stopped staging deployment under its own POSIX account."""

import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys
import time
import warnings
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
from channel import read, write, emit, require, wait_for
from rewrite import adapt, candidate
from gatebykey_runtime import context, request


def secret_field(raw, name, dotenv):
    require(re.fullmatch(r"[A-Z][A-Z0-9_]{1,79}", name))
    if not dotenv:
        value = raw.rstrip(b"\r\n")
        stripped = b""
    else:
        require(b"\x00" not in raw and not raw.startswith(b"\xef\xbb\xbf"))
        lines = raw.splitlines(keepends=True)
        indexes = [
            i
            for i, line in enumerate(lines)
            if re.match(rb"^\s*(?:export\s+)?" + name.encode("ascii") + rb"\s*=", line)
        ]
        require(len(indexes) == 1)
        line = lines.pop(indexes[0])
        value = line.split(b"=", 1)[1].strip()
        if value[:1] in (b"'", b'"'):
            require(value[-1:] == value[:1])
            value = value[1:-1]
        stripped = b"".join(lines)
    require(re.fullmatch(rb"[A-Za-z0-9._+/=:@-]{12,4096}", value) and value not in stripped)
    return value.decode("ascii"), stripped


def discover(root, key_name):
    """Inspect only plain Python sources in a small, preselected deployment."""
    files = []
    visited = total = 0

    def fail(error):
        raise error

    for d, dirs, names in os.walk(root, onerror=fail):
        visited += len(dirs) + len(names)
        require(visited <= 4096)
        dirs[:] = [n for n in dirs if n != "__pycache__"]
        require(all(not (Path(d) / n).is_symlink() for n in dirs))
        for n in names:
            if not n.endswith(".py"):
                continue
            path = Path(d) / n
            raw = read(path, 1_000_000)
            total += len(raw)
            require(total <= 16_000_000 and n != "gatebykey_runtime.py")
            if candidate(raw, key_name):
                files.append(path.relative_to(root))
    return sorted(files)


def inspect_sources(root, files, key_name, policy=None):
    require(root.is_absolute() and root.resolve() == root and root.is_dir())
    if files is None:
        files = discover(root, key_name)
    require(1 <= len(files) <= 64 and len(set(files)) == len(files))
    changes = []
    calls = 0
    for relative in files:
        require(not relative.is_absolute() and relative.suffix == ".py" and ".." not in relative.parts)
        path = root / relative
        raw = read(path, 1_000_000)
        st = path.stat()
        require(st.st_uid == os.getuid() and st.st_mode & 0o7022 == 0)
        migrated, count = adapt(raw, key_name, policy)
        changes.append((path, raw, migrated, stat.S_IMODE(st.st_mode)))
        calls += count
    return changes, calls


def source_identity(path):
    st = path.lstat()
    require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_size <= 65536)
    require(st.st_uid == os.getuid() and st.st_mode & 0o077 == 0)
    require(path.parent.stat().st_mode & 0o022 == 0)
    return (st.st_dev, st.st_ino, st.st_ctime_ns, st.st_mtime_ns, st.st_size, st.st_mode)


def switch(changes):
    applied = []
    try:
        for path, old, new, mode in changes:
            require(read(path, 1_000_000) == old)
            applied.append((path, old, new, mode))
            write(path, new, mode)
            require(read(path, 1_000_000) == new)
    except Exception:
        for path, old, new, mode in reversed(applied):
            if read(path, 1_000_000) == new:
                write(path, old, mode)
        raise


def run(opts):
    require(os.name == "posix" and re.fullmatch(r"[A-Z][A-Z0-9_]{1,79}", opts.key_name))
    if not opts.arm:
        changes, calls = inspect_sources(opts.root, opts.file, opts.key_name)
        print(json.dumps({"state": "supported", "files": len(changes), "calls": calls}))
        return
    require(opts.allow_probe and opts.source and opts.home and opts.sdk and opts.slot and opts.exchange)
    require(30 <= opts.timeout <= 1800 and opts.origin.startswith("https://"))
    folders = (opts.home, opts.slot, opts.exchange, opts.sdk, opts.root)
    for d in folders:
        require(d.is_dir() and d.is_absolute() and d.resolve() == d)
        require(not opts.source.is_relative_to(d) and sum(d.is_relative_to(p) for p in folders) == 1)
    require(opts.source.is_absolute() and opts.source.resolve() == opts.source)
    require(not any((opts.slot / n).exists() for n in ("start", "status.json")))
    envelope = opts.exchange / "envelope.json"
    receipt = opts.exchange / "receipt.json"
    require(not envelope.exists() and not receipt.exists())
    sdk, settings = ctx = context(opts.home, opts.sdk)
    config, signer, token, policy = settings
    require("lease" not in config)
    require(1 <= policy["max_tokens"] and policy["node"] == config["node"])
    changes, calls = inspect_sources(opts.root, opts.file, opts.key_name, policy)
    file_count = len(changes)
    initial = source_identity(opts.source)
    status = opts.slot / "status.json"
    emit(status, {"state": "armed"}, 0o644, new=True)
    stage = "expired"
    try:
        wait_for(opts.slot / "start", opts.timeout)
        require(read(opts.slot / "start", 32) == b"migrate-v1")
        stage = "review_required"
        require(inspect_sources(opts.root, opts.file, opts.key_name, policy) == (changes[:file_count], calls))
        require(source_identity(opts.source) == initial)
        original = read(opts.source, private=True)
        value, clean = secret_field(original, opts.key_name, opts.dotenv)
        require(value != token and all(value.encode() not in old for _, old, _, _ in changes))
        if not opts.keep_source:
            changes.append((opts.source, original, clean, 0o600))
        emit(status, {"state": "running"}, 0o644)
        account = config["account"]
        boxed = sdk.seal(
            policy["node"], dict(account=account, project=config["project"], credentials={"api_key": value})
        )
        ident = str(uuid4())
        packet = sdk.sign(
            signer,
            "migration-v1",
            dict(
                project=config["project"],
                account=account,
                node=policy["node"],
                id=ident,
                origin=opts.origin,
                model=policy["model"],
                max_tokens=policy["max_tokens"],
                expires=int(time.time()) + 180,
                box=boxed.hex(),
            ),
        )
        stage = "check_grant"
        emit(envelope, packet, new=True)
        wait_for(receipt, 120)
        ack = sdk.verify(policy["node"], "migration-receipt-v1", sdk.decode(read(receipt).decode("ascii")))
        require(ack == dict(account=account, id=ident, envelope=sdk.digest(packet)))
        stage = "check_probe"
        # This fixed synthetic request goes through the normal application SDK.
        request(
            ctx,
            model=policy["model"],
            messages=[{"role": "user", "content": "Reply with OK."}],
            max_tokens=min(policy["max_tokens"], 16),
        )
        stage = "check_deployment"
        latest = context(opts.home, opts.sdk)[1]
        require(
            latest[0] == config
            and latest[1].verify_key == signer.verify_key
            and latest[2] == token
            and latest[3] == policy
        )
        require(source_identity(opts.source) == initial and read(opts.source, private=True) == original)
        require(inspect_sources(opts.root, opts.file, opts.key_name, policy) == (changes[:file_count], calls))
        switch(changes)
        emit(
            status,
            {"state": "migrated", "files": file_count, "calls": calls, "source_retained": opts.keep_source},
            0o644,
        )
    except Exception:
        emit(status, {"state": stage}, 0o644)
        raise


if __name__ == "__main__":
    os.umask(0o077)
    warnings.simplefilter("error", SyntaxWarning)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    scope = p.add_mutually_exclusive_group(required=True)
    scope.add_argument("--file", type=Path, action="append")
    scope.add_argument("--discover", action="store_true", help="Review all Python modules below --root")
    p.add_argument("--key-name", required=True)
    for arg in ("home", "sdk", "source", "slot", "exchange"):
        p.add_argument("--" + arg, type=Path)
    p.add_argument("--origin", default="")
    p.add_argument("--timeout", type=int, default=600)
    for arg in ("dotenv", "arm", "allow-probe", "keep-source"):
        p.add_argument("--" + arg, action="store_true")
    try:
        run(p.parse_args())
    except Exception:
        sys.exit("Migration incomplete. Review the local state. No automatic retry.")
