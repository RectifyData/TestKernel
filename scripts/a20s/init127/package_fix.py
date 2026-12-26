#!/usr/bin/env python3
"""Build the A20s Init-127 TWRP installer and restore ZIPs."""
from __future__ import annotations
import argparse
import stat
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def add_file(zf, source, name, mode):
    info = zipfile.ZipInfo(name)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = (stat.S_IFREG | mode) << 16
    zf.writestr(info, Path(source).read_bytes())

def add_text(zf, text, name):
    info = zipfile.ZipInfo(name)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = (stat.S_IFREG | 0o644) << 16
    zf.writestr(info, text.encode())

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    install = args.out_dir / "A20s-Init127-System-Init-Fix.zip"
    restore = args.out_dir / "A20s-Init127-System-Init-Restore.zip"
    readme = """A20s Init-127 Bootstrap Fix (TWRP)

Target: Samsung Galaxy A20s SM-A207M, Android 17 GSI.
Partition map: system root p63, vendor p64, product p65.
The bootstrap reads the live major:minor values for p64 and p65 from sysfs;
it does not assume the same device numbers across kernel builds.
The supplied capture verified p64 and p65 as ext4 and mountable read-only.

The kernel mounts p63 as / and executes /init without a stage argument.
The GSI /init points to second-stage-only /system/bin/init, which exits 127
without selinux_setup. This static AArch64 shim creates early pseudo-filesystems,
mounts vendor p64 and product p65 read-only, then execs:
  /system/bin/init selinux_setup

The normal GSI SELinux setup then loads policy and starts second_stage.

Install: boot TWRP, flash this ZIP, reboot System.
Rollback: flash A20s-Init127-System-Init-Restore.zip in TWRP.
The original /init symlink is preserved as /init.a20s-init127.original.

Write scope: only the root-level /init entry on p63 and its backup symlink.
No boot, recovery, vendor, product, userdata, modem or other partition is flashed.
Hardware boot is not yet verified. Keep TWRP access and the restore ZIP.
"""
    with zipfile.ZipFile(install, "w") as zf:
        add_file(zf, ROOT / "install-update-binary",
                 "META-INF/com/google/android/update-binary", 0o755)
        add_file(zf, args.binary, "payload/init", 0o755)
        add_text(zf, readme, "README.txt")
    with zipfile.ZipFile(restore, "w") as zf:
        add_file(zf, ROOT / "restore-update-binary",
                 "META-INF/com/google/android/update-binary", 0o755)
        add_text(zf, "Flash in TWRP to restore the original /init symlink on p63.\n",
                 "README.txt")
    print(install)
    print(restore)

if __name__ == "__main__":
    main()
