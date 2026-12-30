"""Local handoff primitives shared by the independent operator processes."""

import json
import os
from pathlib import Path
import stat
import tempfile
import time


def require(ok):
    if not ok:
        raise ValueError("Check migration inputs")


def read(path, limit=65536, private=False):
    require(path.is_absolute() and not path.is_symlink() and path.resolve() == path)
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(fd)
        require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_size <= limit)
        if private:
            require(os.name == "posix" and st.st_uid == os.getuid() and st.st_mode & 0o077 == 0)
        data = f.read(limit + 1)
        require(len(data) <= limit)
        return data


def write(path, data, mode=0o600, *, new=False):
    require(path.parent.resolve() == path.parent)
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.chmod(name, mode)
        if new:
            os.link(name, path)
            os.unlink(name)
        else:
            os.replace(name, path)
        if os.name == "posix":
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        Path(name).unlink(missing_ok=True)


def emit(path, value, mode=0o640, **kwargs):
    write(path, json.dumps(value, separators=(",", ":")).encode("ascii"), mode, **kwargs)


def wait_for(path, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if path.is_file() and not path.is_symlink() and path.stat().st_nlink == 1:
            return
        time.sleep(0.25)
    raise TimeoutError()
