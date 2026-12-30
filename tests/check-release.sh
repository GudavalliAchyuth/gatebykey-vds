#!/bin/bash
# CI and local preview. Sign with an ephemeral test key only.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
export PYTHONDONTWRITEBYTECODE=1
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
bash -n setup.sh
shellcheck -e SC1091 setup.sh tests/*.sh
python3 -m unittest discover -s tests -v
bash setup.sh --stage "$tmp/stage"
systemd-analyze verify "$tmp/stage/etc/systemd/system/"gatebykey*.{service,timer}
git -c safe.directory="$PWD" diff --exit-code HEAD -- .
git -c safe.directory="$PWD" archive HEAD --format=zip --prefix=gatebykey-vds/ -o "$tmp/release.zip"
cd "$tmp"
ssh-keygen -q -t ed25519 -N '' -f ephemeral
ssh-keygen -Y sign -f ephemeral -n gatebykey-vds release.zip
printf 'gatebykey ' > allowed
cat ephemeral.pub >> allowed
ssh-keygen -Y verify -f allowed -I gatebykey -n gatebykey-vds -s release.zip.sig < release.zip
sha256sum release.zip
python3 -m zipfile -e release.zip unpacked
bash unpacked/gatebykey-vds/setup.sh --stage "$tmp/from-zip"
diff -r stage from-zip
