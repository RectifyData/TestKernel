#!/usr/bin/env python3
"""Guard CGROUP_SKB socket-lookup helper registration and runtime smoke coverage."""

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]


def require(condition: bool, message: str) -> None:
    if not condition:
        print(f"FAIL: {message}", file=sys.stderr)
        raise SystemExit(1)


source = (ROOT / "net/core/filter.c").read_text(encoding="utf-8")
smoke = (ROOT / "scripts/a20s/bpf-smoke.c").read_text(encoding="utf-8")

match = re.search(
    r"static const struct bpf_func_proto \*\s*cg_skb_func_proto"
    r"\s*\([^)]*\)\s*\{(?P<body>.*?)\n\}",
    source,
    re.S,
)
require(match is not None, "cg_skb_func_proto() is missing")
body = match.group("body")
inet = re.search(r"#ifdef CONFIG_INET(.*?)#endif\b", body, re.S)
require(inet is not None, "CGROUP_SKB CONFIG_INET helper block is missing")

helpers = {
    "sk_lookup_tcp": ("bpf_sk_lookup_tcp_proto", "RET_PTR_TO_SOCKET_OR_NULL", "ARG_PTR_TO_CTX"),
    "sk_lookup_udp": ("bpf_sk_lookup_udp_proto", "RET_PTR_TO_SOCKET_OR_NULL", "ARG_PTR_TO_CTX"),
    "sk_release": ("bpf_sk_release_proto", "RET_INTEGER", "ARG_PTR_TO_SOCK_COMMON"),
    "skc_lookup_tcp": ("bpf_skc_lookup_tcp_proto", "RET_PTR_TO_SOCK_COMMON_OR_NULL", "ARG_PTR_TO_CTX"),
}

for name, (proto_name, return_type, first_arg_type) in helpers.items():
    registration = (
        rf"case\s+BPF_FUNC_{name}\s*:\s*"
        rf"return\s+&{proto_name}\s*;"
    )
    require(re.search(registration, inet.group(1)) is not None,
            f"CGROUP_SKB does not register BPF_FUNC_{name} -> {proto_name}")

    proto = re.search(
        rf"static const struct bpf_func_proto {proto_name}\s*=\s*"
        rf"\{{(.*?)\n\}};",
        source,
        re.S,
    )
    require(proto is not None, f"{proto_name} definition is missing")
    proto_body = proto.group(1)
    require(re.search(rf"\.ret_type\s*=\s*{return_type}", proto_body) is not None,
            f"{proto_name} return type is not {return_type}")
    require(re.search(rf"\.arg1_type\s*=\s*{first_arg_type}", proto_body) is not None,
            f"{proto_name} first-argument type is not {first_arg_type}")
    if name != "sk_release":
        require("ARG_PTR_TO_MEM" in proto_body and "ARG_CONST_SIZE" in proto_body,
                f"{proto_name} tuple pointer/size verifier contract is incomplete")

for name in ("sk_lookup_tcp", "sk_lookup_udp", "skc_lookup_tcp"):
    require(
        f"test_cgroup_skb_socket_lookup_helper(BPF_FUNC_{name})" in smoke,
        f"target smoke test does not load BPF_FUNC_{name} for CGROUP_SKB",
    )

require("BPF_FUNC_sk_release" in smoke,
        "target smoke test does not exercise bpf_sk_release()")

print("PASS: all four skb-context socket helpers are registered for CGROUP_SKB.")
print("PASS: prototype argument/return contracts match the skb helper implementations.")
print("PASS: target verifier smoke covers TCP, UDP, SKC lookup and reference release.")
