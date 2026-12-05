#!/usr/bin/env python3
"""Guard the IPv4/IPv6 cgroup-BPF connect callbacks against dead wiring."""

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]

EXPECTED = {
    "net/ipv4/tcp_ipv4.c": ("tcp_prot", "tcp_v4_pre_connect", "BPF_CGROUP_RUN_PROG_INET4_CONNECT"),
    "net/ipv6/tcp_ipv6.c": ("tcpv6_prot", "tcp_v6_pre_connect", "BPF_CGROUP_RUN_PROG_INET6_CONNECT"),
    "net/ipv4/udp.c": ("udp_prot", "udp_pre_connect", "BPF_CGROUP_RUN_PROG_INET4_CONNECT_LOCK"),
    "net/ipv6/udp.c": ("udpv6_prot", "udpv6_pre_connect", "BPF_CGROUP_RUN_PROG_INET6_CONNECT_LOCK"),
}


def fail(message):
    print(f"FAIL: {message}", file=sys.stderr)
    raise SystemExit(1)


for relative, (proto, callback, hook) in EXPECTED.items():
    source = (ROOT / relative).read_text(encoding="utf-8")
    match = re.search(
        rf"struct proto\\s+{re.escape(proto)}\\s*=\\s*\\{{(.*?)\\n\\}};",
        source,
        re.S,
    )
    if not match:
        fail(f"{relative}: cannot locate struct proto {proto}")
    initializer = match.group(1)
    if not re.search(rf"\\.pre_connect\\s*=\\s*{re.escape(callback)}\\s*,", initializer):
        fail(f"{relative}: {proto} does not register {callback}")
    if not re.search(
        rf"static int {re.escape(callback)}\\s*\\([^{{]+?\\)\\s*\\{{.*?{re.escape(hook)}",
        source,
        re.S,
    ):
        fail(f"{relative}: {callback} does not execute {hook}")
    print(f"OK: {proto} -> {callback} -> {hook}")

print("All IPv4/IPv6 TCP/UDP cgroup-BPF connect callbacks are wired.")
