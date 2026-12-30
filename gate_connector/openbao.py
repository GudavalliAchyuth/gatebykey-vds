"""Optional, owner-managed OpenBao Transit layer around an already sealed VDS grant."""
import argparse
import base64
import http.client
import json
import os
from pathlib import Path
import re
import socket
import stat
import struct
import tempfile
from uuid import UUID

from .policy import require

RUN = Path("/run/gatebykey-openbao")
PREFIX = b"GateByKey/Transit/1\n"
LIMIT = 131072


class Local(http.client.HTTPConnection):
    """No TCP, redirects, environment proxies, or paths supplied by the relay."""

    def connect(self):
        require(RUN.resolve() == RUN and RUN.is_dir())
        parent = RUN.stat()
        require(parent.st_uid == 0 and not parent.st_mode & 0o022)
        path = RUN / "bao.sock"
        info = path.lstat()
        require(stat.S_ISSOCK(info.st_mode) and not info.st_mode & 0o007)
        channel = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            channel.settimeout(4)
            channel.connect(str(path))
            peer = channel.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
            require(struct.unpack("3i", peer)[1] in (0, info.st_uid))
        except BaseException:
            channel.close()
            raise
        self.sock = channel


def _token():
    fd = os.open(RUN / "token", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as source:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= 4096)
        require(info.st_uid == 0 and not info.st_mode & 0o137)
        value = source.read(4097).strip()
    require(re.fullmatch(rb"[!-~]{1,4096}", value))
    return value.decode("ascii")


def _request(account, operation, body):
    require(str(UUID(account)) == account and operation in ("encrypt", "decrypt"))
    conn = Local("localhost", timeout=4)
    try:
        conn.connect()
        conn.request("POST", f"/v1/transit/{operation}/gatebykey-{account}",
                     json.dumps(body).encode("ascii"),
                     {"X-Vault-Token": _token(), "Content-Type": "application/json"})
        with conn.getresponse() as response:
            require(response.status == 200)
            raw = response.read(LIMIT + 1)
            require(len(raw) <= LIMIT)
            return json.loads(raw)["data"]
    finally:
        conn.close()


def open_box(account, container):
    """The returned bytes are still sealed to the VDS node."""
    require(container.startswith(PREFIX) and len(container) <= LIMIT)
    value = container[len(PREFIX):].decode("ascii")
    require(re.fullmatch(r"vault:v[1-9][0-9]*:[A-Za-z0-9+/=]+", value))
    result = _request(account, "decrypt", {"ciphertext": value})
    sealed = base64.b64decode(result["plaintext"], validate=True)
    require(48 < len(sealed) <= 65536)
    return sealed


def manage(home, account, *, protect=False):
    from . import node
    from .secure import open_credentials
    require(str(UUID(account)) == account)
    require(home.is_absolute() and home.resolve() == home and home.is_dir())
    require(home.stat().st_uid == os.getuid() and not home.stat().st_mode & 0o077)
    config = node.base_config(home)
    require(account in config["accounts"])
    path = home / (account + ".box")
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and before.st_size <= LIMIT)
    require(before.st_uid == os.getuid() and not before.st_mode & 0o077)
    original = path.read_bytes()
    wrapped = original.startswith(PREFIX)
    require(protect or wrapped)
    sealed = open_box(account, original) if wrapped else original
    require(48 < len(sealed) <= 65536)
    key = node.private(home / "node.key")
    require(key.verify_key.encode().hex() == config["node"])
    content = open_credentials(key, sealed)
    require(content["project"] == config["project"] and content["account"] == account)
    if wrapped:
        return
    response = _request(account, "encrypt", {"plaintext": base64.b64encode(sealed).decode("ascii")})
    replacement = PREFIX + response["ciphertext"].encode("ascii")
    require(open_box(account, replacement) == original)
    fd, name = tempfile.mkstemp(dir=home, prefix=".transit-")
    try:
        with os.fdopen(fd, "wb") as target:
            target.write(replacement)
            target.flush()
            os.fsync(target.fileno())
        require(os.path.samestat(before, path.lstat()) and path.read_bytes() == original)
        os.replace(name, path)
        directory = os.open(home, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(name).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("protect", "verify"))
    parser.add_argument("account", type=UUID)
    parser.add_argument("--home", type=Path, default=Path("/var/lib/gatebykey"))
    args = parser.parse_args()
    try:
        manage(args.home, str(args.account), protect=args.action == "protect")
    except Exception:
        parser.exit(1, "Transit check failed. Verify the grant, local socket and scoped token.\n")
    print("OpenBao Transit protection verified. No provider request sent.")


if __name__ == "__main__":
    main()
