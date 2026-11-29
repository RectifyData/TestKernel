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
symbols=["BPF_MAP_TYPE_HASH","BPF_MAP_TYPE_ARRAY","BPF_MAP_TYPE_LRU_HASH","BPF_MAP_TYPE_RINGBUF","BPF_MAP_TYPE_SK_STORAGE","BPF_OBJ_GET_INFO_BY_FD","BPF_BTF_LOAD","BPF_LINK_CREATE","BPF_MAP_FREEZE","BPF_PROG_TYPE_CGROUP_SKB","BPF_PROG_TYPE_SCHED_CLS","BPF_PROG_TYPE_CGROUP_SOCK_ADDR"]
bind=["BINDER_SET_CONTEXT_MGR_EXT","BINDER_GET_NODE_INFO_FOR_REF","BINDER_ENABLE_ONEWAY_SPAM_DETECTION","BINDER_FREEZE","BINDER_GET_FROZEN_INFO","BR_ONEWAY_SPAM_SUSPECT"]
report={"kernel_version":".".join(re.search(r"^"+k+r"\s*=\s*(\d+)",source("Makefile"),re.M).group(1) for k in ("VERSION","PATCHLEVEL","SUBLEVEL")),
"config":{x:enabled(x) for x in ("BPF","BPF_SYSCALL","BPF_JIT","CGROUP_BPF","CGROUP_PIDS","PSI","ASHMEM","ANDROID_BINDER_IPC","COMPAT","MEMCG","SECCOMP_FILTER","EXT4_FS","EXT4_FS_SECURITY","FS_ENCRYPTION","DM_CRYPT","ION_MSM","SYNC_FILE","USB_CONFIGFS_F_FS","USB_CONFIGFS_F_MTP","USB_CONFIGFS_F_PTP")},
"bpf_uapi_tokens":{x:bool(re.search(r"\b"+x+r"\b",bpf)) for x in symbols},
"binder_uapi_tokens":{x:bool(re.search(r"\b"+x+r"\b",binder)) for x in bind},
"madvise_wipeonfork_source":all(x in source(p) for p,x in [("mm/madvise.c","case MADV_WIPEONFORK:"),("kernel/fork.c","VM_WIPEONFORK"),("include/uapi/asm-generic/mman-common.h","MADV_WIPEONFORK")]),
"cpuset_v2_mode_source": "CGRP_ROOT_CPUSET_V2_MODE" in source("kernel/cgroup.c") and "is_in_v2_mode" in source("kernel/cpuset.c"),
"netlink_xperm_legacy_parse_only": "AVTAB_XPERMS_NLMSG" in source("security/selinux/ss/avtab.c"),
"capability_query_compat_only": "arg2 >= 38 && arg2 <= 40" in source("security/commoncap.c"),
"fscrypt_modern_key_ioctl_header": "FS_IOC_ADD_ENCRYPTION_KEY" in source("include/uapi/linux/fscrypt.h"),
"epoll_pwait2_source": all("epoll_pwait2" in source(p) for p in ("fs/eventpoll.c","arch/arm64/include/asm/unistd32.h","include/uapi/asm-generic/unistd.h")),
"close_range_source": all("close_range" in source(p) for p in ("fs/file.c","fs/open.c","arch/arm64/include/asm/unistd32.h","include/uapi/asm-generic/unistd.h")),
"erofs_configured":enabled("EROFS_FS"),
"experimental_review_config":{x:enabled(x) for x in ("FUSE_BPF","UCLAMP_TASK","UCLAMP_TASK_GROUP","USERFAULTFD","ANDROID_BINDERFS","A20S_ION_DMA_HEAPS","BPF_EVENTS")},
"ion_dma_heap_bridge_source":(root/"drivers/dma-buf/a20s-ion-heaps.c").exists(),
"runtime_tested":False,"android17_boot_verified":False,"note":"Header token presence does not prove syscall or HAL behavior. Missing tokens identify backport candidates, not necessarily boot blockers."}
Path(sys.argv[2]).write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report,indent=2))
