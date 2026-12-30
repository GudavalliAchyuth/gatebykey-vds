#!/bin/bash
# Linux only. All interfaces, synthetic listeners and firewall changes are in two disposable namespaces.
set -euo pipefail
cd "$(dirname "$0")/.."
s=$(mktemp -d)
export s
trap 'rm -f -- "$s/config" "$s/firewall"; rmdir -- "$s"' EXIT
unshare -Urn bash <<'ISOLATED'
set -euo pipefail
ip link set lo up
unshare -n sleep 35 &
peer=$!
trap 'kill "$peer" "${servers[@]}" 2>/dev/null || true' EXIT
sleep .2
test "$(readlink /proc/self/ns/net)" != "$(readlink /proc/$peer/ns/net)"
ip link add node0 type veth peer name peer0
ip link set peer0 netns "$peer"
ip addr add 192.0.2.1/24 dev node0
ip link set node0 up
other(){ nsenter -n -t "$peer" "$@"; }
other ip addr add 192.0.2.2/24 dev peer0
other ip addr add 192.0.2.4/24 dev peer0
other ip link set peer0 up
other ip link set lo up
serve='import socket, time
socks=[]
for p in (443,8443,53):
 s=socket.socket()
 s.bind(("0.0.0.0",p))
 s.listen(10)
 socks.append(s)
time.sleep(20)'
python3 -c "$serve" &
servers=("$!")
nsenter -n -t "$peer" python3 -c "$serve" &
servers+=("$!")
sleep .3
check='import socket, sys
host, port, want=sys.argv[1:]
s=socket.socket()
s.settimeout(.75)
rc=s.connect_ex((host,int(port)))
print(host,port,"passed" if not rc else "blocked")
if (rc==0)!=(want=="yes"): sys.exit(1)'
other python3 -c "$check" 192.0.2.1 443 yes
python3 -c "$check" 192.0.2.2 8443 yes
printf '%s\n' '{"dns":["192.0.2.2"],"https":["192.0.2.2","2001:db8::2"]}' > "$s/config"
python3 -IB system/network.py "$s/config" | sed 's/"gatebykey"/0/g' > "$s/firewall"
# Both tests run as UID 0 inside a new user namespace.
nft -c -f "$s/firewall"
nft -f "$s/firewall"
other python3 -c "$check" 192.0.2.1 443 no
other python3 -c "$check" 192.0.2.1 8443 no
python3 -c "$check" 192.0.2.2 443 yes
python3 -c "$check" 192.0.2.2 53 yes
python3 -c "$check" 192.0.2.2 8443 no
python3 -c "$check" 192.0.2.4 443 no
python3 -c "$check" 192.0.2.4 53 no
{ echo 'delete table inet gbk_node'; cat "$s/firewall"; } | nft -f -
python3 -c "$check" 192.0.2.2 443 yes
nft list tables
ISOLATED
