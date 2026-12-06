#!/usr/bin/env python3
"""Static regression checks for Android netd's blocked-port cgroup BPF path."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def section(source: str, start: str, end: str) -> str:
    begin = source.find(start)
    if begin < 0:
        return ""
    finish = source.find(end, begin + len(start))
    return source[begin:] if finish < 0 else source[begin:finish]


checks = []
bpf_types = read("include/linux/bpf_types.h")
filter_src = read("net/core/filter.c")
cgroup_src = read("kernel/bpf/cgroup.c")
inet4_src = read("net/ipv4/af_inet.c")
inet6_src = read("net/ipv6/af_inet6.c")
config = read("arch/arm64/configs/a20s_gsi.config")
smoke = read("scripts/a20s/bpf-smoke.c")

sock_addr_proto = section(
    filter_src,
    "sock_addr_func_proto(enum bpf_func_id",
    "sk_filter_func_proto(enum bpf_func_id",
)
sock_addr_access = section(
    filter_src,
    "sock_addr_is_valid_access(int off",
    "sock_ops_is_valid_access(int off",
)
sock_addr_convert = section(
    filter_src,
    "sock_addr_convert_ctx_access(enum bpf_access_type",
    "sock_ops_convert_ctx_access(enum bpf_access_type",
)
run_sock_addr = section(
    cgroup_src,
    "int __cgroup_bpf_run_filter_sock_addr(",
    "int __cgroup_bpf_run_filter_sock_ops(",
)

checks.extend([
    ("CGROUP_SOCK_ADDR program type is registered",
     "BPF_PROG_TYPE(BPF_PROG_TYPE_CGROUP_SOCK_ADDR, cg_sock_addr)" in bpf_types),
    ("sock_addr programs inherit map_lookup_elem helper support",
     "return bpf_base_func_proto(func_id);" in sock_addr_proto),
    ("user_port is readable by the sock_addr verifier",
     "case bpf_ctx_range(struct bpf_sock_addr, user_port):" in sock_addr_access
     and "if (size != size_default)" in sock_addr_access),
    ("user_port is translated from sockaddr sin6_port",
     "case offsetof(struct bpf_sock_addr, user_port):" in sock_addr_convert
     and "sin6_port" in sock_addr_convert),
    ("cgroup sock_addr runner forwards the supplied sockaddr",
     "ctx.uaddr = uaddr" in run_sock_addr
     and "BPF_PROG_RUN_ARRAY" in run_sock_addr),
    ("IPv4 inet_bind invokes the cgroup bind hook",
     "BPF_CGROUP_RUN_PROG_INET4_BIND(sk, uaddr);" in inet4_src),
    ("IPv6 inet6_bind invokes the cgroup bind hook",
     "BPF_CGROUP_RUN_PROG_INET6_BIND(sk, uaddr);" in inet6_src),
    ("GSI profile enables BPF syscalls and cgroup BPF",
     "CONFIG_BPF=y" in config and "CONFIG_BPF_SYSCALL=y" in config
     and "CONFIG_CGROUP_BPF=y" in config),
    ("blocked_ports_map ARRAY ABI test is present",
     "test_blocked_ports_array" in smoke
     and "BPF_MAP_TYPE_ARRAY" in smoke
     and "blocked_ports_map" in smoke
     and "a.max_entries = 1024" in smoke),
    ("IPv4 and IPv6 bind verifier smoke tests are wired",
     "test_cgroup_sock_addr_bind_map(BPF_CGROUP_INET4_BIND)" in smoke
     and "test_cgroup_sock_addr_bind_map(BPF_CGROUP_INET6_BIND)" in smoke
     and "BPF_FUNC_map_lookup_elem" in smoke),
])

failed = False
for label, passed in checks:
    print(f"{'PASS' if passed else 'FAIL'}: {label}")
    failed |= not passed

if failed:
    sys.exit(1)
print(f"Validated {len(checks)} Android netd bind-BPF source contracts.")
