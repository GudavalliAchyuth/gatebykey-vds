"""Compare live nft rules to the approved plan, and alert on DNS drift."""
import ipaddress
import fcntl
import grp
import os
import tempfile
import json
from pathlib import Path
import socket
import subprocess
import sys
from urllib.parse import urlsplit

APP = Path(__file__).resolve().parent
ETC = Path("/etc/gatebykey")
sys.path.insert(0, str(APP))
from network import render, unique


def read_config():
    path = ETC / "network.json"
    if path.is_symlink() or path.stat().st_uid or path.stat().st_mode & 0o077:
        raise ValueError("Check network.json owner and mode")
    cfg = json.loads(path.read_text(), object_pairs_hook=unique)
    if set(cfg) not in ({"dns", "https"}, {"dns", "https", "https_hosts"}):
        raise ValueError("Invalid network config")
    names = cfg.get("https_hosts", [])
    if type(names) is not list or len(names) > 32 or not all(type(n) is str for n in names):
        raise ValueError("Invalid HTTPS host list")
    return cfg


def save(name, data):
    with tempfile.NamedTemporaryFile(dir=ETC, delete=False) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, ETC / name)


def resolve_plan(cfg, found):
    if not set(found) <= set(cfg.get("https_hosts", [])):
        raise ValueError("Missing address approval")
    if type(cfg["https"]) is not list or not all(type(a) is str for a in cfg["https"]):
        raise ValueError("Invalid static addresses")
    pins = set(cfg["https"])
    for hosts in found.values():
        if type(hosts) is not list or not hosts:
            raise ValueError("Empty name result")
        for value in hosts:
            addr = ipaddress.ip_address(value)
            if not addr.is_global or addr.is_multicast or getattr(addr, "ipv4_mapped", None):
                raise ValueError("Dynamic DNS requires public unicast IP")
            pins.add(str(addr))
    return render({"dns": cfg["dns"], "https": sorted(pins)}).encode()


def installed():
    active = ETC / "approved.json"
    if active.is_file():
        cfg, resolved = json.loads(active.read_text())
    else:
        cfg, resolved = read_config(), {}
    return resolve_plan(cfg, resolved)



def normalized(data):
    # Handles change at each load. Rule order and contents must remain identical.
    return [{kind: {k: v for k, v in body.items() if k != "handle"}}
            for item in json.loads(data)["nftables"] for kind, body in item.items() if kind != "metainfo"]


def verify(offline=False):
    expected = installed()
    if expected != (ETC / "guard.nft").read_bytes():
        raise ValueError("configuration differs")
    if offline:
        return
    listing = ["/usr/sbin/nft", "-j", "list", "table", "inet", "gbk_node"]
    try:
        isolated = subprocess.check_output(["/usr/bin/unshare", "-n", "--", "/bin/sh", "-ec",
        "/usr/sbin/nft -f - && /usr/sbin/nft -j list table inet gbk_node"], input=expected)
    except (OSError, subprocess.CalledProcessError):
        print("GBK_ISOLATED_CHECK_UNAVAILABLE", file=sys.stderr)
        raise
    if normalized(isolated) != normalized(subprocess.check_output(listing)):
        raise ValueError("active rules differ")
    # Publish only verified dynamic destinations, never credentials or writable rules.
    active = ETC / "approved.json"
    cfg, found = json.loads(active.read_text()) if active.is_file() else (read_config(), {})
    routes = {host: found.get(host, []) for host in cfg.get("https_hosts", [])}
    dest = Path("/run/gatebykey-routes.json")
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        f.write(json.dumps(routes, sort_keys=True).encode())
        os.fchown(f.fileno(), 0, grp.getgrnam("gatebykey").gr_gid)
        os.fchmod(f.fileno(), 0o640)
    os.replace(f.name, dest)


def dns():
    from gate_connector.node import base_config
    cfg = json.load(sys.stdin)
    pins = {ipaddress.ip_address(a) for a in cfg["https"]}
    accounts = base_config(Path("/var/lib/gatebykey"))["accounts"]
    names = {"gatebykey.com"} | {urlsplit(a["origin"]).hostname for a in accounts.values()}
    dynamic = set(cfg.get("https_hosts", []))
    # Ignore pre-approved hosts without an active grant (e.g. after revocation).
    if dynamic - names:
        print("GBK_DYNAMIC_HOST_NO_GRANT", file=sys.stderr)
    found = {}
    for name in sorted(names):
        rows = socket.getaddrinfo(name, 443, type=socket.SOCK_STREAM, flags=socket.AI_ADDRCONFIG)
        if not rows:
            raise ValueError("Empty result")
        addresses = sorted({r[4][0] for r in rows})
        if name in dynamic:
            found[name] = addresses
        elif any(ipaddress.ip_address(a) not in pins for a in addresses):
            raise ValueError("Static network approval required")
    print(json.dumps(found, sort_keys=True))


def refresh(manual):
    cfg = read_config()
    active = ETC / "approved.json"
    if not manual and active.exists() and json.loads(active.read_text())[0] != cfg:
        raise ValueError("Pending operator changes, run --network")
    result = subprocess.check_output(["/usr/sbin/runuser", "-u", "gatebykey", "--", "/usr/bin/python3",
                                      "-IB", __file__, "resolve"], input=json.dumps(cfg).encode(), timeout=30)
    found = json.loads(result, object_pairs_hook=unique)
    plan = resolve_plan(cfg, found)
    cached = json.dumps([cfg, found], sort_keys=True).encode()
    if not manual and active.exists() and cached == active.read_bytes():
        return
    present = subprocess.run(["/usr/sbin/nft", "list", "table", "inet", "gbk_node"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    batch = (b"delete table inet gbk_node\n" if present else b"") + plan
    subprocess.run(["/usr/sbin/nft", "-c", "-f", "-"], input=batch, check=True)
    previous = {name: (ETC / name).read_bytes() if (ETC / name).is_file() else None
                for name in ("guard.nft", "approved.json")}
    rollback = None
    if present:
        try:
            old_plan = installed()
            if old_plan == previous["guard.nft"]:
                rollback = b"delete table inet gbk_node\n" + old_plan
        except (ValueError, OSError):
            pass
        subprocess.run(["/usr/sbin/nft", "-f", "-"], input=batch, check=True)
    try:
        save("guard.nft", plan)
        save("approved.json", cached)
        if present:
            verify()
    except Exception:
        # Reinstall only a previously approved plan, never arbitrary live rules.
        try:
            if present:
                if rollback is None:
                    raise ValueError("No previous approval")
                subprocess.run(["/usr/sbin/nft", "-f", "-"], input=rollback, check=True)
            for name, old in previous.items():
                if old is None:
                    (ETC / name).unlink(missing_ok=True)
                elif not (ETC / name).is_file() or (ETC / name).read_bytes() != old:
                    save(name, old)
            if present:
                verify()
            print("GBK_NETWORK_ROLLED_BACK", file=sys.stderr)
        except Exception:
            print("GBK_NETWORK_RECOVERY_REQUIRED", file=sys.stderr)
            if present:
                subprocess.run(["systemctl", "--no-block", "stop", "gatebykey.service"], check=True)
        raise
    print("GBK_NETWORK_APPROVED" if manual else "GBK_ADDRESSES_REFRESHED")


def main(action):
    if action == "resolve":
        dns()
        return
    with open("/run/gatebykey-network.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if action in ("verify", "watch", "activate"):
            try:
                if action == "activate":
                    verify(offline=True)
                    subprocess.run(["/usr/sbin/nft", "-f", ETC / "guard.nft"], check=True)
                verify()
            except Exception:
                print("GBK_FIREWALL_DRIFT: verify live rules before restarting", file=sys.stderr)
                if action == "activate":
                    # The stock template has no allowed destinations and drops new ingress.
                    subprocess.run(["/usr/sbin/nft", "-f", APP / "guard.nft"], check=True)
                if action == "watch":
                    subprocess.run(["systemctl", "--no-block", "stop", "gatebykey.service"], check=True)
                sys.exit(1)
        if action in ("apply", "watch"):
            refresh(action == "apply")


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except Exception:
        sys.exit("GBK_NETWORK_CHECK_FAILED: check DNS and approved host names or pins")
