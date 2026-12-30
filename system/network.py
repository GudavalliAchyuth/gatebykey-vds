"""Render exact numeric destinations. This program does not look up any hostnames."""
import ipaddress
import json
import sys
from pathlib import Path


def unique(items):
    values = dict(items)
    if len(values) != len(items):
        raise ValueError("Duplicate network setting")
    return values


def render(config):
    if type(config) is not dict or set(config) != {"dns", "https"}:
        raise ValueError("Expected dns and https arrays")
    rules = []
    for group in ("dns", "https"):
        entries = config[group]
        if type(entries) is not list or not 1 <= len(entries) <= 128:
            raise ValueError("Supply 1 to 128 exact addresses for " + group)
        ips = {4: set(), 6: set()}
        for entry in entries:
            if type(entry) is not str or "%" in entry:
                raise ValueError("Expected a numeric IP address")
            addr = ipaddress.ip_address(entry)
            if addr.is_unspecified or addr.is_multicast or getattr(addr, "ipv4_mapped", None):
                raise ValueError("Invalid address type")
            if group == "https" and (addr.is_loopback or addr.is_link_local):
                raise ValueError("HTTPS must use a remote address")
            ips[addr.version].add(str(addr))
        for version, targets in ips.items():
            if not targets:
                continue
            family = "ip" if version == 4 else "ip6"
            hosts = "{ " + ", ".join(sorted(targets)) + " }"
            for port in (["udp dport 53", "tcp dport 53"] if group == "dns" else ["tcp dport 443"]):
                rules.append(f'        meta skuid "gatebykey" {family} daddr {hosts} {port} accept')
    template = Path(__file__).with_name("guard.nft").read_text(encoding="utf-8")
    marker = "        # DESTINATIONS"
    if template.count(marker) != 1:
        raise ValueError("Missing firewall template marker")
    return template.replace(marker, "\n".join(rules))


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"), object_pairs_hook=unique)
    print(render(data), end="")
