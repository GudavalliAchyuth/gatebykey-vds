"""Offline maintainer step. Never execute scripts from a catalog checkout."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gate_connector import provider_catalog as trusted  # noqa: E402

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("file", type=Path)
parser.add_argument("--sha256", required=True, help="Independently reviewed digest")
parser.add_argument("--write", action="store_true", help="Update the checkout for review")
args = parser.parse_args()
with args.file.open("rb") as stream:
    data = stream.read(trusted.LIMIT + 1)
trusted.load(data, args.sha256)
if args.write:
    path = ROOT / "gate_connector/provider_data.py"
    if path.is_symlink() or path.stat().st_nlink != 1:
        raise ValueError("Invalid snapshot path")
    path.write_bytes(('"""Pinned by tools/pin_catalog.py. Do not edit by hand."""\n'
                      f'SHA256 = "{args.sha256}"\nDATA = {data!r}\n').encode("ascii"))
elif trusted.DATA != data:
    raise SystemExit("Snapshot differs from the reviewed artifact")
print("Checked catalog", args.sha256)
