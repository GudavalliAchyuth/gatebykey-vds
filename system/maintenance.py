"""Root-only, offline maintenance for dedicated Debian nodes. No downloads."""
import argparse
import fcntl
import hashlib
import json
import os
import pwd
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path

APP = Path("/opt/gatebykey")
STATE = Path("/var/lib/gatebykey")
CONF = Path("/etc/gatebykey")
UNITS = Path("/etc/systemd/system")
PREVIOUS = Path("/opt/gatebykey-previous")
SERVICE = "gatebykey.service"
TIMER = "gatebykey-watch.timer"
GUARD = "gatebykey-guard.service"
BACKUP_TIMER = "gatebykey-backup.timer"
UNIT_NAMES = (SERVICE, GUARD, TIMER, "gatebykey-watch.service", BACKUP_TIMER, "gatebykey-backup.service")
PENDING = APP.parent / ".gatebykey-pending"
BARRIER = UNITS / "gatebykey.service.d/90-update.conf"
RESTORING = STATE.parent / ".gatebykey-restoring"
HOLD = CONF / "recovery.hold"


def require(condition, label):
    if not condition:
        raise ValueError(label)


def run(*cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def active(unit):
    return subprocess.run(["systemctl", "is-active", "--quiet", unit]).returncode == 0


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def grant_digest():
    # Keep the latest value in an independent operator record, outside the backup.
    files = sorted([*STATE.glob("*.policy.json"), *STATE.glob("*.box")])
    entries = []
    for path in files:
        require(stat.S_ISREG(path.lstat().st_mode), "Unexpected grant file")
        entries.append([path.name, digest(path)])
    return hashlib.sha256(json.dumps(entries, separators=(",", ":")).encode()).hexdigest()


def trusted(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022,
            "Expected a root-owned regular file without group/other write permission")


def preflight(app=APP, state=STATE, archive=False, reconciled=False):
    run("runuser", "-u", "gatebykey", "--", "/usr/bin/python3", "-EsB", "-m",
        "gate_connector.selfhost", "--home", state, "check", *(["--archive"] if archive and not any(state.glob("*.policy.json")) else []),
        *(["--reconciled"] if reconciled else []), cwd=app)


def ready():
    marker = STATE / "runtime/ready"

    def snapshot():
        try:
            info = marker.lstat()
        except FileNotFoundError:
            return None
        if stat.S_ISREG(info.st_mode) and info.st_size == 2:
            return info.st_ino, info.st_ctime_ns, info.st_mtime_ns
        return None

    previous = snapshot()
    run("systemctl", "start", SERVICE)
    for _ in range(40):
        current = snapshot()
        if current and current != previous and active(SERVICE):
            return
        time.sleep(1)
    raise RuntimeError("No successful relay poll. Check network and journal.")


def backup(dest, recipient):
    require(not dest.exists() and not dest.is_symlink(), "Choose a new backup file")
    require(recipient.startswith("age1"), "Supply a public age recipient")
    require(not active(SERVICE), "Stop the connector for a consistent backup")
    preflight(archive=True)
    account = pwd.getpwnam("gatebykey")
    require((STATE / "runtime").is_dir() and not (STATE / "runtime").is_symlink(), "Unexpected runtime")
    sources = [STATE / "node.key", STATE / "node.json", STATE / "runtime/journal.db",
               *sorted(STATE.glob("*.policy.json")), *sorted(STATE.glob("*.box")), CONF / "network.json"]
    require(not list((STATE / "runtime").glob("journal.db-*")), "Unclean SQLite state. Recover the journal first.")
    require(not list((STATE / "runtime/receipts").glob("*.json")), "Process pending receipts before backup.")
    with tempfile.NamedTemporaryFile(dir=dest.parent) as output:
        with subprocess.Popen(["age", "-r", recipient], stdin=subprocess.PIPE, stdout=output) as child:
            with child.stdin, tarfile.open(fileobj=child.stdin, mode="w|") as archive:
                for path in sources:
                    info = path.lstat()
                    uid = 0 if path.parent == CONF else account.pw_uid
                    require(info.st_uid == uid and stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
                            "Unexpected state file type or owner")
                    archive.add(path, arcname=path.name, recursive=False)
            require(child.wait() == 0, "Backup encryption failed")
        os.fsync(output.fileno())
        os.link(output.name, dest)
    print("Encrypted backup SHA-256", digest(dest), flush=True)


def exchange(first, second):
    # Debian 13 coreutils. Refuse cross-device copies or non-atomic fallback.
    run("/usr/bin/mv", "--exchange", "--no-copy", "-T", first, second)


def atomic_file(path, data, mode=0o600):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
        os.fchmod(f.fileno(), mode)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def finish_restore():
    require(not active(SERVICE) and not active(GUARD), "Restore requires isolation")
    if not HOLD.exists() and (RESTORING / ".digest").exists():
        trusted(RESTORING / ".digest")
        atomic_file(HOLD, (RESTORING / ".digest").read_bytes())
    require(HOLD.is_file(), "No isolated restore on hold")
    if not (STATE / "node.json").exists():
        require((RESTORING / "node.json").is_file(), "Missing staged state")
        exchange(STATE, RESTORING)
    (STATE / ".digest").unlink(missing_ok=True)
    preflight(APP, STATE, archive=True)
    require((CONF / "network.json").is_file(), "Missing network settings")
    os.sync()
    if RESTORING.exists():
        require(not (RESTORING / "node.json").exists(), "Do not remove enrolled state")
        shutil.rmtree(RESTORING)
    print("Restore staged. Keep the old node stopped. Verify identity, revocations and journal.")


def restore(args):
    require(not active(SERVICE) and not active(GUARD), "Restore on a fresh isolated node")
    require(not (STATE / "node.json").exists() and not list(STATE.glob("*.box")) and
            not list(STATE.glob("*.policy.json")), "Never overwrite an enrolled node")
    require(not (CONF / "approved.json").exists(), "Restore before network activation")
    trusted(args.identity)
    require(not args.identity.stat().st_mode & 0o077, "Protect the recovery identity")
    require(digest(args.archive) == args.sha256, "Backup does not match the independent digest")
    account = pwd.getpwnam("gatebykey")
    require(not HOLD.exists() and not RESTORING.exists(), "Use resume-restore first")
    tmp = Path(tempfile.mkdtemp(dir=STATE.parent, prefix=".gbk-restore-"))
    try:
        (tmp / "runtime").mkdir(mode=0o700)
        names = set()
        total = 0
        with subprocess.Popen(["age", "-d", "-i", args.identity, args.archive], stdout=subprocess.PIPE) as child:
            with child.stdout, tarfile.open(fileobj=child.stdout, mode="r|") as archive:
                for member in archive:
                    name = member.name
                    total += member.size
                    require(member.isfile() and name not in names and total <= 4 * 1024**3 and
                            (name in ("node.key", "node.json", "journal.db", "network.json")
                             or re.fullmatch(r"[a-f0-9-]{36}\.(?:policy\.json|box)", name)), "Invalid backup inventory")
                    names.add(name)
                    path = (tmp / "runtime" if name == "journal.db" else tmp) / name
                    with archive.extractfile(member) as stream, path.open("xb") as dest:
                        shutil.copyfileobj(stream, dest)
                while child.stdout.read(65536):
                    pass
            require(child.wait() == 0, "Backup decryption failed")
        require({"node.key", "node.json", "journal.db", "network.json"} <= names, "Incomplete backup")
        net = (tmp / "network.json").read_bytes()
        (tmp / "network.json").unlink()
        for path in [*tmp.rglob("*"), tmp]:
            os.chown(path, account.pw_uid, account.pw_gid)
        preflight(APP, tmp, archive=True)
        atomic_file(CONF / "network.json", net)
        atomic_file(tmp / ".digest", args.sha256.encode())
        tmp.rename(RESTORING)
        os.sync()
        atomic_file(HOLD, args.sha256.encode())
        os.sync()
        finish_restore()
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)


def unpack_release(path, source):
    """Expand a verified release into a new private directory without following archive links."""
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        require(0 < len(entries) <= 1024 and sum(f.file_size for f in entries) < 16 * 1024**2,
                "Unexpected release size")
        names = set()
        for item in entries:
            name = item.filename.removesuffix("/")
            parts = name.split("/")
            kind = stat.S_IFMT(item.external_attr >> 16)
            require(parts[0] == "gatebykey-vds" and name not in names and len(parts) <= 16
                    and item.filename == item.orig_filename and len(name) <= 255
                    and all(p not in ("", ".", "..") and "\\" not in p for p in parts)
                    and (len(parts) > 1 or item.is_dir())
                    and kind in (0, stat.S_IFDIR if item.is_dir() else stat.S_IFREG),
                    "Invalid release path")
            names.add(name)
        for item in entries:
            if not item.is_dir():
                target = source / item.filename
                target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                with archive.open(item) as incoming, target.open("xb") as output:
                    shutil.copyfileobj(incoming, output)
                    require(output.tell() == item.file_size, "Release member size mismatch")


def stage_release(archive, stage):
    trusted(archive)
    require(archive.stat().st_size <= 16 * 1024**2, "Unexpected archive size")
    trusted(CONF / "release.pub")
    signature = Path(str(archive) + ".sig")
    trusted(signature)
    pub = (CONF / "release.pub").read_text().split()
    require(len(pub) >= 2 and pub[0] == "ssh-ed25519", "Expected an independently pinned Ed25519 key")
    allowed = stage / "allowed"
    allowed.write_text("gatebykey " + " ".join(pub[:2]) + "\n")
    with archive.open("rb") as stream, (stage / "release.zip").open("xb") as copy:
        shutil.copyfileobj(stream, copy)
    with (stage / "release.zip").open("rb") as stream:
        run("ssh-keygen", "-Y", "verify", "-f", allowed, "-I", "gatebykey", "-n", "gatebykey-vds",
            "-s", signature, stdin=stream)
    source = stage / "source"
    source.mkdir()
    unpack_release(stage / "release.zip", source)
    run("bash", source / "gatebykey-vds/setup.sh", "--stage", stage / "image")


def image_digest(target):
    entries = []
    for path in [target, *sorted(target.rglob("*"))]:
        info = path.lstat()
        require(info.st_uid == 0 and not info.st_mode & 0o022 and
                (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)), "Untrusted rollback image")
        entries.append([str(path.relative_to(target)), info.st_mode, digest(path) if path.is_file() else None])
    return hashlib.sha256(json.dumps(entries, separators=(",", ":")).encode()).hexdigest().encode()


def verify_image(target, pin):
    trusted(pin)
    require(image_digest(target) == pin.read_bytes(), "Rollback image differs. Use trusted recovery media.")


def save_version(target):
    shutil.copytree(APP, target / "app", symlinks=True)
    (target / "units").mkdir()
    for name in UNIT_NAMES:
        path = UNITS / name
        if path.is_file():
            shutil.copy2(path, target / "units" / name)


def switch_image(app, units):
    exchange(APP, app)
    for name in UNIT_NAMES:
        path = units / name
        if path.is_file():
            atomic_file(UNITS / name, path.read_bytes(), 0o644)
        else:
            (UNITS / name).unlink(missing_ok=True)
    os.sync()
    run("systemctl", "daemon-reload")


def block_start():
    BARRIER.parent.mkdir(mode=0o755, exist_ok=True)
    atomic_file(BARRIER, b"[Unit]\nConditionPathExists=!/opt/.gatebykey-pending\n", 0o644)
    os.sync()
    run("systemctl", "daemon-reload")


def unblock_start():
    BARRIER.unlink(missing_ok=True)
    os.sync()
    run("systemctl", "daemon-reload")


def enabled(unit):
    return subprocess.run(["systemctl", "is-enabled", "--quiet", unit]).returncode == 0


def recover_update():
    require((PENDING / "app").is_dir(), "No interrupted update")
    run("systemctl", "daemon-reload")
    run("systemctl", "stop", SERVICE)
    block_start()
    verify_image(PENDING, CONF / "pending.sha256")
    with tempfile.TemporaryDirectory(dir=APP.parent, prefix=".gbk-return-") as name:
        work = Path(name)
        shutil.copytree(PENDING / "app", work / "app")
        switch_image(work / "app", PENDING / "units")
        preflight()
        if not active(GUARD):
            run("systemctl", "start", GUARD)
        if (APP / "netcheck.py").exists():
            run("/usr/bin/python3", "-IB", APP / "netcheck.py", "verify")
        unblock_start()
        if (APP / "VERSION").exists():
            ready()
        else:
            run("systemctl", "start", SERVICE)
            require(active(SERVICE), "Check prior service")
        for timer in (TIMER, BACKUP_TIMER):
            if (PENDING / timer).is_file():
                run("systemctl", "enable", "--now", timer)
        PENDING.rename(work / "completed")
        os.sync()


def change(args):
    require(not HOLD.exists() and not Path("/run/gatebykey-lock-pending").exists(), "Finish recovery or trial first")
    require(not PENDING.exists() and not BARRIER.exists(), "Use recover-update first")
    require(active(GUARD) and active(SERVICE), "Expected active guard and service")
    with tempfile.TemporaryDirectory(dir="/opt", prefix=".gbk-update-") as name:
        work = Path(name)
        if args.action == "upgrade":
            stage_release(args.release, work)
            candidate, units = work / "image/opt/gatebykey", work / "image/etc/systemd/system"
        else:
            require((PREVIOUS / "app").is_dir(), "No local rollback image")
            verify_image(PREVIOUS, CONF / "previous.sha256")
            shutil.copytree(PREVIOUS, work / "rollback")
            candidate, units = work / "rollback/app", work / "rollback/units"
        run("systemd-analyze", "verify", *sorted(units.glob("*.service")))
        prior = work / "prior"
        save_version(prior)
        for timer in (TIMER, BACKUP_TIMER):
            if enabled(timer):
                (prior / timer).touch()
        atomic_file(CONF / "pending.sha256", image_digest(prior))
        os.sync()
        prior.rename(PENDING)
        os.sync()
        try:
            for timer in (TIMER, BACKUP_TIMER):
                if (PENDING / timer).exists():
                    run("systemctl", "disable", "--now", timer)
            if (UNITS / TIMER).exists():
                run("systemctl", "stop", "gatebykey-watch.service")
            run("systemctl", "stop", SERVICE)
            backup(args.backup, args.recipient)
            block_start()
            switch_image(candidate, units)
            if (APP / "netcheck.py").exists():
                run("/usr/bin/python3", "-IB", APP / "netcheck.py", "verify")
            preflight()
            unblock_start()
            if (APP / "VERSION").exists():
                ready()
            else:
                run("systemctl", "start", SERVICE)
                time.sleep(3)
                require(active(SERVICE), "Previous service failed")
            for timer in (TIMER, BACKUP_TIMER):
                if (UNITS / timer).exists() and (timer == TIMER or (PENDING / timer).is_file()):
                    run("systemctl", "enable", "--now", timer)
        except BaseException:
            recover_update()
            raise
        if PREVIOUS.exists():
            PREVIOUS.rename(work / "retired")
        PENDING.rename(PREVIOUS)
        os.replace(CONF / "pending.sha256", CONF / "previous.sha256")
        os.sync()
        print("Switched code only. Current journal and grants preserved.")


def approve_restore(args):
    require(not RESTORING.exists(), "Use resume-restore first")
    require(HOLD.is_file() and not active(SERVICE), "Expected an isolated restore on hold")
    preflight(reconciled=True)
    require(json.loads((STATE / "node.json").read_text())["node"] == args.verified_node,
            "Unexpected node identity")
    require(grant_digest() == args.grants_sha256, "Grant inventory differs. Reconcile revocations offline.")
    HOLD.unlink()


def main():
    os.umask(0o077)
    require(os.geteuid() == 0, "Root console required")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for kind in ("backup", "upgrade", "rollback"):
        sub = commands.add_parser(kind)
        if kind == "upgrade":
            sub.add_argument("release", type=Path)
        sub.add_argument("--recipient", required=True)
        sub.add_argument("--backup", required=True, type=Path)
    sub = commands.add_parser("restore")
    sub.add_argument("archive", type=Path)
    sub.add_argument("--sha256", required=True)
    sub.add_argument("--identity", required=True, type=Path)
    sub = commands.add_parser("approve-restore")
    commands.add_parser("grant-digest")
    sub.add_argument("--grants-sha256", required=True)
    sub.add_argument("--verified-node", required=True)
    sub.add_argument("--reconciled", required=True, action="store_true")
    commands.add_parser("resume-restore")
    commands.add_parser("recover-update")
    commands.add_parser("scheduled-backup")
    args = parser.parse_args()
    with open("/run/gbk-maintenance.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("GBK_MAINTENANCE_BUSY")
        if args.action == "scheduled-backup":
            location = Path("/mnt/gatebykey-backup")
            pin = CONF / "backup.recipient"
            trusted(pin)
            require(location.is_mount() and location.stat().st_uid == 0 and
                    not location.stat().st_mode & 0o077, "Expected private mounted backup volume")
            args.recipient = pin.read_text().strip()
            args.backup = location / time.strftime("checkpoint-%Y%m%dT%H%M%SZ.age", time.gmtime())
        if args.action in ("backup", "scheduled-backup"):
            require(not (HOLD.exists() or PENDING.exists() or Path("/run/gatebykey-lock-pending").exists()),
                    "Finish maintenance before backup")
            running = active(SERVICE)
            if running:
                run("systemctl", "stop", SERVICE)
            try:
                backup(args.backup, args.recipient)
            finally:
                if running:
                    try:
                        ready()
                    except Exception:
                        print("GBK_BACKUP_RESTART_FAILED", file=sys.stderr)
                        raise
        elif args.action == "recover-update":
            recover_update()
        elif args.action == "resume-restore":
            finish_restore()
        elif args.action == "restore":
            restore(args)
        elif args.action == "grant-digest":
            require(not HOLD.exists() and not RESTORING.exists(), "Use the independent pre-restore record")
            preflight(archive=True)
            print(grant_digest())
        elif args.action == "approve-restore":
            approve_restore(args)
        else:
            change(args)


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        sys.exit(str(exc))
    except Exception as exc:
        sys.exit("Maintenance failed: " + type(exc).__name__ + ". Check service and backup state.")
