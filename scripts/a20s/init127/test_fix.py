#!/usr/bin/env python3
"""Static validation for the A20s init bootstrap and TWRP ZIPs."""
from __future__ import annotations
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

binary = Path(sys.argv[1])
raw = binary.read_bytes()
assert raw[:4] == b"\x7fELF", "not ELF"
assert raw[4] == 2 and raw[5] == 1, "not little-endian ELF64"
assert struct.unpack_from("<H", raw, 16)[0] == 2, "not ET_EXEC"
assert struct.unpack_from("<H", raw, 18)[0] == 183, "not AArch64"
phoff = struct.unpack_from("<Q", raw, 32)[0]
phentsize, phnum = struct.unpack_from("<HH", raw, 54)
phdrs = [raw[phoff+i*phentsize:phoff+(i+1)*phentsize] for i in range(phnum)]
assert all(struct.unpack_from("<I", p, 0)[0] != 3 for p in phdrs), "PT_INTERP present"
assert any(struct.unpack_from("<I", p, 0)[0] == 1 for p in phdrs), "no PT_LOAD"

root = Path(__file__).resolve().parent
source = (root / "bootstrap.c").read_text()
for token in ("/system/bin/init", "selinux_setup", "/dev/block/mmcblk0p64",
              "/dev/block/mmcblk0p65", "/system/product", "/debug_ramdisk",
              "/second_stage_resources"):
    assert token in source, "missing source token: " + token
for script in (root / "install-update-binary", root / "restore-update-binary"):
    subprocess.run(["sh", "-n", str(script)], check=True)

install = binary.parent / "A20s-Init127-System-Init-Fix.zip"
restore = binary.parent / "A20s-Init127-System-Init-Restore.zip"
for archive, expected in (
    (install, {"META-INF/com/google/android/update-binary", "payload/init", "README.txt"}),
    (restore, {"META-INF/com/google/android/update-binary", "README.txt"}),
):
    assert archive.is_file(), "missing ZIP: " + str(archive)
    with zipfile.ZipFile(archive) as zf:
        assert set(zf.namelist()) == expected, "unexpected ZIP manifest"
        assert zf.testzip() is None, "ZIP CRC failure"
        upd = zf.getinfo("META-INF/com/google/android/update-binary")
        assert (upd.external_attr >> 16) & 0o111, "update-binary not executable"
        if "payload/init" in expected:
            assert zf.read("payload/init") == raw, "packaged init differs from ELF"
            info = zf.getinfo("payload/init")
            assert (info.external_attr >> 16) & 0o111, "init not executable"

print("PASS: static AArch64 ELF, no PT_INTERP, stage handoff and mount targets")
print("PASS: shell syntax, ZIP manifests, executable modes, payload identity and CRC")
