#!/usr/bin/env python3
"""Record kernel source and resolved-config capabilities, not runtime certification."""
import json, re, sys
from pathlib import Path
root=Path(__file__).resolve().parents[2]
cfg=Path(sys.argv[1]).read_text()
def source(p):
    return (root/p).read_text(errors="replace")
def enabled(k):
    return bool(re.search(r"^CONFIG_"+re.escape(k)+r"=y$",cfg,re.M))
bpf=source("include/uapi/linux/bpf.h")
binder=source("include/uapi/linux/android/binder.h")
symbols=["BPF_MAP_TYPE_HASH","BPF_MAP_TYPE_ARRAY","BPF_MAP_TYPE_LRU_HASH","BPF_MAP_TYPE_RINGBUF","BPF_MAP_TYPE_SK_STORAGE","BPF_OBJ_GET_INFO_BY_FD","BPF_BTF_LOAD","BPF_LINK_CREATE","BPF_MAP_FREEZE","BPF_PROG_TYPE_CGROUP_SKB","BPF_PROG_TYPE_SCHED_CLS","BPF_PROG_TYPE_CGROUP_SOCK_ADDR","BPF_PROG_TYPE_KPROBE","BPF_PROG_TYPE_TRACEPOINT","BPF_PROG_TYPE_RAW_TRACEPOINT","BPF_MAP_TYPE_XSKMAP","BPF_MAP_TYPE_REUSEPORT_SOCKARRAY"]
bind=["BINDER_SET_CONTEXT_MGR_EXT","BINDER_GET_NODE_INFO_FOR_REF","BINDER_ENABLE_ONEWAY_SPAM_DETECTION","BINDER_FREEZE","BINDER_GET_FROZEN_INFO","BR_ONEWAY_SPAM_SUSPECT"]
report={"kernel_version":".".join(re.search(r"^"+k+r"\s*=\s*(\d+)",source("Makefile"),re.M).group(1) for k in ("VERSION","PATCHLEVEL","SUBLEVEL")),
"config":{x:enabled(x) for x in ("BPF","BPF_SYSCALL","BPF_JIT","CGROUP_BPF","BPF_EVENTS","KPROBES","KPROBE_EVENT","TRACEPOINTS","PERF_EVENTS","XDP_SOCKETS","LWTUNNEL_BPF","BPF_STREAM_PARSER","NET_SOCK_MSG","CGROUP_PIDS","PSI","ASHMEM","ANDROID_BINDER_IPC","COMPAT","MEMCG","SECCOMP_FILTER","EXT4_FS","EXT4_FS_SECURITY","FS_ENCRYPTION","DM_CRYPT","ION_MSM","SYNC_FILE","USB_CONFIGFS_F_FS","USB_CONFIGFS_F_MTP","USB_CONFIGFS_F_PTP")},
"bpf_uapi_tokens":{x:bool(re.search(r"\b"+x+r"\b",bpf)) for x in symbols},
"binder_uapi_tokens":{x:bool(re.search(r"\b"+x+r"\b",binder)) for x in bind},
"android_visible_release":(lambda m:m.group(1) if m else "native")(re.search(r"^CONFIG_A20S_ANDROID_510_UTS_RELEASE=\"(.*)\"$",cfg,re.M)) if enabled("A20S_ANDROID_510_UTS_COMPAT") else ("6.1.57-a20s-compat" if enabled("A20S_ANDROID_61_UTS_COMPAT") else "native"),
"modern_syscall_table_tokens":{name:bool(re.search(r"^#define __NR_"+name+r"\s+\d+",source("include/uapi/asm-generic/unistd.h"),re.M)) for name in ("pidfd_open","pidfd_send_signal","close_range","epoll_pwait2","process_mrelease","memfd_secret","io_uring_setup","io_uring_enter","io_uring_register")},
"runtime_tested":False,"android17_boot_verified":False,"note":"Header token presence does not prove syscall or HAL behavior. Missing tokens identify backport candidates, not necessarily boot blockers."}
Path(sys.argv[2]).write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report,indent=2))
