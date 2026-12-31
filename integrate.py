"""Stage GateByKey in an offline Python chat checkout. No project imports, credentials or network."""

import argparse
import ast
import hashlib
import json
import os
import re
import stat
import sys
import warnings
from functools import partial
from pathlib import Path
from types import SimpleNamespace

BASE = Path(__file__).resolve().parent
MIG = BASE / "integrations" / "migrate"
sys.path.insert(0, str(MIG))
import gatebykey_runtime as runtime  # noqa: E402
from channel import read, write  # noqa: E402
from rewrite import adapt, candidate  # noqa: E402
from worker import switch  # noqa: E402

PACKAGE = "gatebykey_runtime"
SKIP = {"__pycache__", "venv", "node_modules", "dist", "build", "site-packages"}
BUNDLE = {
    "__init__.py": MIG / "gatebykey_runtime.py",
    "_bridge.py": BASE / "integrations" / "mcp" / "server.py",
    "LICENSE": BASE / "LICENSE",
    "README.md": MIG / "ACTIVATE.md",
}


class Review(Exception):
    """Only fixed, non-sensitive reasons go to stdout."""


def need(condition, reason):
    if not condition:
        raise Review(reason)


def source_paths(root):
    def fail(error):
        raise error

    visited = 0
    for folder, dirs, names in os.walk(root, onerror=fail):
        here = Path(folder)
        visited += len(dirs) + len(names)
        need(visited <= 10000, "select_smaller_component")
        dirs[:] = sorted(n for n in dirs if not n.startswith(".") and n not in SKIP)
        for name in dirs:
            path = here / name
            need(not path.is_symlink() and path.resolve() == path, "linked_directory")
            need(name != PACKAGE or here == root, "runtime_collision")
        if here == root and PACKAGE in dirs:
            dirs.remove(PACKAGE)
        for name in sorted(names):
            if name.startswith(".") or not name.endswith(".py"):
                continue
            need(name != PACKAGE + ".py", "runtime_collision")
            yield here / name


def snapshot(root, key_name):
    total = calls = 0
    edits, ready = [], []
    for path in source_paths(root):
        raw = read(path, 1_000_000)
        total += len(raw)
        need(total <= 16_000_000, "select_smaller_component")
        tree = ast.parse(raw.decode("utf-8"))
        installed = any(isinstance(n, ast.ImportFrom) and n.module == PACKAGE for n in ast.walk(tree))
        if installed:
            compile(tree, "<prepared>", "exec")
            ready.append((path, raw))
        if not candidate(raw, key_name):
            continue
        need(not installed, "mixed_integration")
        st = path.stat()
        if os.name == "posix":
            need(st.st_uid == os.getuid() and st.st_mode & 0o7022 == 0, "source_permissions")
        need(st.st_mode & stat.S_IWUSR, "source_read_only")
        try:
            migrated, count = adapt(raw, key_name)
        except (ValueError, KeyError, TypeError):
            raise Review("unsupported_chat_or_key_use") from None
        edits.append((path, raw, migrated, stat.S_IMODE(st.st_mode)))
        calls += count
        need(len(edits) <= 64, "select_smaller_component")
    return edits, calls, ready


def fingerprint(root, sources):
    return sorted(
        [path.relative_to(root).as_posix(), hashlib.sha256(data).hexdigest()] for path, data in sources
    )


def verify_bundle(root, key_name, ready):
    package = root / PACKAGE
    need(package.is_dir() and package.resolve() == package and not package.is_symlink(), "runtime_collision")
    for name, origin in BUNDLE.items():
        data = read(package / name)
        legacy = name == "__init__.py" and not (package / "connection.id").exists() and hashlib.sha256(data).hexdigest() == (
            "cea6590bc3eb84bdcea6c724eeb2a3404fd9a19f702774da16563834309c5883"
        )
        # Existing app bundles use only settings(), unchanged by the MCP input guard.
        old_bridge = name == "_bridge.py" and hashlib.sha256(data).hexdigest() == (
            "7e42cc0b3c2e3aeeea8dacdd8473a6e4d493caeb46fb5d1eb5c56e2b35482b8f"
        )
        previous = {
            "__init__.py": "5d70b1f95a67a95ce7ab8866d904e1c560086b9c3c1b374ab8078101ca7c2e6f",
            "_bridge.py": "f8cd7476f5054aa203779e0330f9f8092467b0fcd523244198664b228a413d04",
        }
        known = name in previous and hashlib.sha256(data).hexdigest() == previous[name]
        need(legacy or old_bridge or known or data == origin.read_bytes(), "runtime_changed")
    saved = json.loads(read(package / "prepared.json"))
    need(
        ready
        and saved["files"] == fingerprint(root, ready)
        and saved["key_name"] == key_name
        and type(saved["calls"]) is int
        and saved["calls"] > 0,
        "review_existing_changes",
    )
    return saved["calls"]


def offline_test():
    # Exercise the reviewed adapter, never import an application or user-provided SDK.
    sent = []

    def submit(*args, **kwargs):
        sent.append(args[4]["model"])
        return {"status": "completed", "result": {"text": "OK"}}

    ctx = (
        SimpleNamespace(submit=submit),
        ({}, None, "test-only", {"model": "fixture", "max_tokens": 16, "node": "local"}),
    )
    create = partial(runtime.request, ctx, model="fixture", messages=[{"role": "user", "content": "test"}])
    need(create().choices[0].message.content == "OK", "adapter_check_failed")
    try:
        create(max_tokens=17)
    except ValueError:
        pass
    else:
        raise Review("policy_check_failed")
    need(sent == ["fixture"], "adapter_check_failed")


def integrate(root, key_name, apply=False, check=False, expected_snapshot=None):
    need(sys.version_info >= (3, 12), "python_3_12_required")
    need(re.fullmatch(r"[A-Z][A-Z0-9_]{1,79}", key_name), "invalid_key_name")
    need(root.is_dir() and not root.is_symlink(), "invalid_project")
    root = root.resolve()
    need(
        root.parent != root and not BASE.is_relative_to(root) and not root.is_relative_to(BASE),
        "separate_checkout_required",
    )
    bundle = root / PACKAGE
    edits, calls, ready = snapshot(root, key_name)
    if expected_snapshot is not None:
        need((edits, calls, ready) == expected_snapshot, "source_changed")
    if bundle.exists() or bundle.is_symlink() or ready:
        need(not edits, "mixed_integration")
        calls = verify_bundle(root, key_name, ready)
        offline_test()
        return dict(state="verified", files=len(ready), calls=calls, offline_check="passed")
    need(not check, "not_prepared")
    need(bool(edits), "no_supported_python_chat")
    if not apply:
        return dict(state="supported", files=len(edits), calls=calls)

    offline_test()
    expected = [(path, new) for path, _, new, _ in edits]
    record = dict(key_name=key_name, files=fingerprint(root, expected), calls=calls)
    files = {name: origin.read_bytes() for name, origin in BUNDLE.items()}
    files["prepared.json"] = (json.dumps(record, sort_keys=True) + "\n").encode()
    created = []
    bundle.mkdir(mode=0o755)
    try:
        for name, data in files.items():
            dest = bundle / name
            write(dest, data, mode=0o644, new=True)
            created.append(dest)
        verify_bundle(root, key_name, expected)
        need(snapshot(root, key_name) == (edits, calls, []), "source_changed")
        switch(edits)
    except Exception:
        for dest in reversed(created):
            if read(dest) == files[dest.name]:
                dest.unlink()
        bundle.rmdir()
        raise
    return dict(state="prepared", files=len(edits), calls=calls, offline_check="passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project", type=Path, default=Path.cwd(), help="Stopped Python application source root"
    )
    parser.add_argument(
        "--key-name", default="OPENAI_API_KEY", help="Field name only. Never pass a key value."
    )
    action = parser.add_mutually_exclusive_group()
    action.add_argument(
        "--apply", action="store_true", help="Prepare code only. Does not read or transfer any key."
    )
    action.add_argument("--check", action="store_true", help="Verify an existing preparation offline")
    args = parser.parse_args()
    warnings.simplefilter("error", SyntaxWarning)
    try:
        result = integrate(args.project, args.key_name, args.apply, args.check)
    except Review as exc:
        result = {"state": "review_required", "reason": str(exc)}
    except (SyntaxError, SyntaxWarning, UnicodeError):
        result = {"state": "review_required", "reason": "invalid_python_source"}
    except Exception:
        result = {"state": "review_required", "reason": "check_files_permissions_and_runtime"}
    print(json.dumps(dict(**result, live=False, credentials_changed=False)))
    return 2 if result["state"] == "review_required" else 0


if __name__ == "__main__":
    sys.exit(main())
