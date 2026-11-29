#!/usr/bin/env python3
"""Adapt the pinned upstream Legacy commit to the original Linux 4.9 APIs."""
from pathlib import Path
import subprocess
import sys

root = Path(sys.argv[1])
assert subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip() == "e5f5ec998de88b9fc43c62cff8f7ae12d3f4800a"
def edit(path, fn):
    p = root / "kernel" / path
    original = p.read_text()
    revised = fn(original)
    p.write_text(revised)
def replace(s, old, new):
    if old in s:
        return s.replace(old, new)
    if new in s:
        return s
    raise RuntimeError("missing compatibility anchor: " + old)
def compat_io(s):
    # Replace only actual function-call spellings (also harmless in comments).
    return s.replace("kernel_read(", "ksu_kernel_read_compat(").replace("kernel_write(", "ksu_kernel_write_compat(")
def add_compat(s, anchor):
    inc = '#include "compat/kernel_compat.h"'
    return s if inc in s else replace(s, anchor, anchor + "\n" + inc)
edit("hook/setuid_hook.c", lambda s: replace(s, "#include <linux/sched/signal.h>", "#include <linux/sched.h>"))
edit("infra/su_mount_ns.c", lambda s: replace(replace(s, "#include <linux/sched/task.h>", "#include <linux/sched.h>"), "long ret = ns_get_path(&ns_path, pid1_task, &mntns_operations);", "long ret = PTR_ERR_OR_ZERO(ns_get_path(&ns_path, pid1_task, &mntns_operations));"))
edit("manager/apk_sign.c", lambda s: compat_io(add_compat(s, '#include "manager/apk_sign.h"')))
edit("manager/throne_tracker.c", lambda s: compat_io(add_compat(s, '#include "manager/apk_sign.h"')))
edit("policy/allowlist.c", lambda s: compat_io(s.replace("#include <linux/compiler_types.h>\n", "")))
edit("policy/app_profile.c", lambda s: s.replace("#include <linux/sched/user.h>\n", "").replace("#include <linux/sched/signal.h>\n", ""))
edit("runtime/ksud_integration.c", lambda s: compat_io(s.replace("#include <linux/sched/signal.h>", "#include <linux/sched.h>")))
edit("runtime/boot_event.c", lambda s: replace(s, "track_throne(true);", "track_throne(false);"))
print("Applied pinned KernelSU Legacy Linux 4.9 compatibility edits")
