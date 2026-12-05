#!/usr/bin/env python3
"""Regression checks for Android Tethering BPF socket-storage compatibility."""

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"FAIL: {message}")


verifier = (ROOT / "kernel/bpf/verifier.c").read_text()
storage = (ROOT / "net/core/bpf_sk_storage.c").read_text()

# The helper implementation must reject request/time-wait sockets before
# using the pointer as a full struct sock.
helper = re.search(
    r"BPF_CALL_4\(bpf_sk_storage_get,.*?\n\}",
    storage,
    re.S,
)
require(helper is not None, "bpf_sk_storage_get implementation is missing")
helper_body = helper.group(0)
guard = helper_body.find("if (!sk_fullsock(sk))")
lookup = helper_body.find("sk_storage_lookup(sk, map, true)")
require(guard >= 0 and lookup > guard,
        "sk_storage_get must check sk_fullsock() before storage lookup")

# The declared helper prototype accepts sock_common. Retain this declaration
# for program types that use the common socket argument directly.
proto = re.search(
    r"const struct bpf_func_proto bpf_sk_storage_get_proto\s*=\s*\{(.*?)\};",
    storage,
    re.S,
)
require(proto is not None, "bpf_sk_storage_get_proto is missing")
require(
    re.search(r"\.arg2_type\s*=\s*ARG_PTR_TO_SOCK_COMMON", proto.group(1)) is not None,
    "bpf_sk_storage_get must declare ARG_PTR_TO_SOCK_COMMON",
)

# Some Android 5.10 netd BPF objects are verified against a helper prototype
# typed as ARG_PTR_TO_SOCKET. Permit only the common-prefix type for get.
socket_arg = re.search(
    r"\} else if \(arg_type == ARG_PTR_TO_SOCKET\) \{(.*?)"
    r"\n\s*\} else if \(arg_type == ARG_PTR_TO_SPIN_LOCK\)",
    verifier,
    re.S,
)
require(socket_arg is not None, "ARG_PTR_TO_SOCKET verifier branch is missing")
socket_body = socket_arg.group(1)
require("type == PTR_TO_SOCK_COMMON" in socket_body and
        "meta->func_id == BPF_FUNC_sk_storage_get" in socket_body,
        "sock_common compatibility for sk_storage_get is missing")
require("BPF_FUNC_sk_storage_delete" not in socket_body,
        "sock_common must not be accepted for sk_storage_delete")

print("PASS: sk_storage_get accepts the validated sock_common path; delete remains strict.")
