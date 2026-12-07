#!/usr/bin/env python3
"""Regression guard for Android netlink xperm parsing on the 4.9 SELinux policy reader."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
avtab_c = (ROOT / "security/selinux/ss/avtab.c").read_text(encoding="utf-8")
avtab_h = (ROOT / "security/selinux/ss/avtab.h").read_text(encoding="utf-8")


def require(condition, message):
    if not condition:
        print(f"FAIL: {message}", file=sys.stderr)
        raise SystemExit(1)


require("#define AVTAB_XPERMS_NLMSG" in avtab_h and
        "AVTAB_XPERMS_NLMSG" in avtab_c,
        "SELinux must identify the 0x03 netlink xperm selector")

compat_guard = "xperms.specified != AVTAB_XPERMS_NLMSG &&"
require(compat_guard in avtab_c,
        "netlink xperms must not enter the legacy Android-M ioctl layout")

read_driver = "rc = next_entry(&xperms.driver, fp, sizeof(u8));"
read_perms = "rc = next_entry(buf32, fp, sizeof(u32)*ARRAY_SIZE(xperms.perms.p));"
decode_perms = "xperms.perms.p[i] = le32_to_cpu(buf32[i]);"
drop_rule = "if (xperms.specified == AVTAB_XPERMS_NLMSG)\n\t\t\treturn 0;"
store_rule = "datum.u.xperms = &xperms;"
for marker, message in [
    (read_driver, "normal-format xperm driver byte must be consumed"),
    (read_perms, "complete xperm permission bitmap must be consumed"),
    (decode_perms, "permission bitmap must be decoded before dropping"),
    (drop_rule, "unsupported netlink xperm node must be dropped after parsing"),
    (store_rule, "supported ioctl xperm nodes must still be stored"),
]:
    require(marker in avtab_c, message)

if not (avtab_c.index(read_driver) < avtab_c.index(read_perms) <
        avtab_c.index(decode_perms) < avtab_c.index(drop_rule) <
        avtab_c.index(store_rule)):
    raise SystemExit("FAIL: netlink xperm consume/drop ordering is incorrect")

require("policydb_type_isvalid(pol, key.source_type)" in avtab_c and
        "policydb_class_isvalid(pol, key.target_class)" in avtab_c,
        "ordinary SELinux type/class validation must remain enabled")

print("PASS: netlink xperms use the correct binary layout")
print("PASS: unsupported netlink xperm records are consumed and discarded safely")
print("PASS: standard SELinux type/class validation remains enabled")
