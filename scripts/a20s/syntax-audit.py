#!/usr/bin/env python3
"""Targeted checks for recurring integration defects; compiler is authoritative."""
from pathlib import Path
import argparse
import collections
import re

root = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser()
parser.add_argument("--log", type=Path)
args = parser.parse_args()
if args.log:
    errors = collections.defaultdict(list)
    seen = set()
    for line in args.log.read_text(errors="replace").splitlines():
        line = re.sub(r"\x1b\[[0-9;]*m", "", line)
        line = re.sub(r"^\d{4}-\d\d-\d\dT\S+\s+", "", line)
        if not re.search(r"(?:fatal error:|error:|undefined reference|multiple definition|Permission denied|Missing GSI config)", line):
            continue
        if line in seen:
            continue
        seen.add(line)
        match = re.match(r"(.+?):\d+(?::\d+)?:", line)
        errors[match.group(1) if match else "Build system / linker"].append(line)
    print(f"{len(seen)} distinct diagnostic lines across {len(errors)} groups")
    for path, lines in sorted(errors.items()):
        print(f"\n{path} ({len(lines)})")
        for line in lines:
            print(f"  {line}")
    raise SystemExit(0)

def read(path):
    return (root / path).read_text(errors="replace")

failures = []
def check(label, condition):
    print(("PASS " if condition else "FAIL ") + label)
    if not condition:
        failures.append(label)

fork = read("kernel/fork.c")
fd = read("fs/file.c")
check("single close_range implementation", len(re.findall(r"^int __close_range\(", fd, re.M)) == 1)
check("compat robust futex declaration", "extern void compat_exit_robust_list(struct task_struct *curr);" in read("include/linux/compat.h"))
check("legacy mm_release linkage", len(re.findall(r"^void mm_release\(", fork, re.M)) == 1)
check("no missing newer futex lifecycle API", not re.search(r"\bfutex_(?:init_task|exec_release|exit_release)\(", fork))
check("HugeTLB init enabled/disabled declarations", read("include/linux/hugetlb.h").count("void hugetlb_count_init(") == 2)
check("fscrypt UAPI kernel include", "#include <uapi/linux/fscrypt.h>" in read("include/uapi/linux/fs.h"))
for path in ("fs/ext4/ioctl.c", "fs/f2fs/file.c"):
    source = read(path)
    check(path + ": software key ioctl availability", "CONFIG_FS_ENCRYPTION_INLINE_CRYPT" not in source and "FS_IOC_ADD_ENCRYPTION_KEY" in source)
check("ARM64 native syscall count", "#define __NR_syscalls 442" in read("include/uapi/asm-generic/unistd.h"))
check("ARM64 compat syscall count", bool(re.search(r"#define __NR_compat_syscalls\s+442\b",read("arch/arm64/include/asm/unistd.h"))))
if failures:
    raise SystemExit(f"{len(failures)} integration preflight checks failed")
print("Preflight passed; full cross-compilation still required.")
