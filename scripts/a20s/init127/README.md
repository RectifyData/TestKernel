# Samsung Galaxy A20s — Init-127 system-root handoff fix

The supplied pstore record shows that Linux successfully mounts system partition
p63 as the root filesystem and then panics after PID 1 exits with status 127.
The target Android 17 GSI has /init -> /system/bin/init, but that executable is
the second-stage init and expects an explicit stage argument. With
skip_initramfs, the kernel starts it directly with argc=1.

## Fix

The TWRP installer replaces only the root-level /init symlink on p63 with a
small static AArch64 bootstrap. It creates the early mount targets and pseudo
filesystems normally prepared by first-stage init, mounts sysfs, reads the live major:minor values for vendor p64 and product
p65, creates their block nodes from those values, mounts both ext4 partitions
read-only, then executes:

    /system/bin/init selinux_setup

The GSI's own SELinux setup stage then loads policy, enters enforcing mode,
and execs the same init binary with second_stage. The GSI's second-stage init
is not replaced.

The product partition is mounted at /system/product because the target GSI's
/product path resolves there.

The device-node numbers are read from
/sys/block/mmcblk0/mmcblk0p64/dev and
/sys/block/mmcblk0/mmcblk0p65/dev at boot. This avoids relying on fixed major
and minor values baked into a recovery or a different kernel build.

## Install and rollback

1. Boot TWRP.
2. Flash A20s-Init127-System-Init-Fix.zip.
3. Reboot System.

The original /init -> /system/bin/init symlink is preserved as
/init.a20s-init127.original on p63. To roll back, flash
A20s-Init127-System-Init-Restore.zip from TWRP.

## Write scope

Only the /init directory entry on system p63 and its backup symlink are
changed. The installer does not flash boot, recovery, vendor, product,
userdata, modem, or any other partition. During boot, the shim mounts
vendor p64 and product p65 read-only.

## Rebuild and validation

Run:

    bash scripts/a20s/init127/build-init127.sh /path/to/output

The host tests verify AArch64 ELF64 ET_EXEC, absence of PT_INTERP, stage and
partition references, shell syntax, ZIP manifests, executable ZIP modes,
payload identity, and CRCs.

Build validation is automated through GitHub Actions and published as an
experimental prerelease. Hardware boot has not yet been verified on the
physical SM-A207M. Keep TWRP access and the restore ZIP available.
