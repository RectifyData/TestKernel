# Galaxy A20s recovery boot-failure review

## Scope and authoritative evidence

The authoritative evidence for the bootloop is `/home/ubuntu/upload/logs.zip`, SHA-256
`4b1b42d2373798e85d638807a814f65764e46c694a2234ae19859506f5af2f91`. It contains
`kernel.txt`, `last_kmsg.txt`, `logcat.txt`, and `recovery.log`. The archive is a
recovery/TWRP-oriented capture and includes `androidboot.boot_recovery=1`.

The archive contains more than one kernel-log segment, including a 4.9.227-perf+
segment and an older 4.9.195-perf+ segment. This review does not merge their
individual timestamps or treat the older ramoops capture as authoritative. The
conclusion below is based on the complete boot-failure sequence in the
`logs.zip` `last_kmsg.txt`/`logcat.txt` material.

## Actual bootloop cause

The reboot is an intentional Android-init reboot, not a kernel panic. The decisive
sequence is:

1. `NetBpfLoad` processes `/apex/com.android.tethering/etc/bpf/mainline/netd.o`.
2. It skips many programs because the reported BPF compatibility kernel version
   (`0x50a00ef`) and/or BPF API level are outside the ranges embedded in the
   userspace objects.
3. Creation of `blocked_ports_map` fails with `Invalid argument (-22)`, including
   a retry without BTF.
4. `NetBpfLoad` emits `=== CRITICAL FAILURE LOADING BPF PROGRAMS ===` and
   `--- DO NOT EXPECT SYSTEM TO BOOT SUCCESSFULLY ---`.
5. `netd` and then `netd1shot` receive `SIGABRT`.
6. Android init reports `Service netd1shot has 'reboot_on_failure' option and
   failed, shutting down system.`
7. Init requests `reboot,netd1shot-fail`; the kernel records
   `Restarting system with command 'netd1shot-fail'`.

Therefore the observed bootloop cause is a modern Android tethering/netd BPF
bundle being incompatible with the running 4.9 kernel/BPF ABI, followed by the
userspace `reboot_on_failure` policy for `netd1shot`. The kernel is executing the
reboot requested by init; it is not crashing first.

## Kernel-side assessment

The active `a20s-modern-backports` branch already enables the relevant baseline
features in its A20s profiles, including `CONFIG_BPF`, `CONFIG_BPF_SYSCALL`,
`CONFIG_BPF_JIT`, `CONFIG_CGROUP_BPF`, `CONFIG_NET_CLS_BPF`, and
`CONFIG_NET_ACT_BPF`. It also contains a large, explicitly staged BPF backport
from the 5.10-era implementation, plus cgroup-hook repairs and BPF loader errno
diagnostics. The source tree has no `netd`, `NetBpfLoad`, `netd1shot`, init service
definition, or Android BPF object source to patch.

The log demonstrates more than one incompatibility class: version/API-range
selection rejects programs, the `blocked_ports_map` create path returns `-EINVAL`
even after the loader's no-BTF retry, and multiple uprobe/BPF loads also return
`-EINVAL`. A kernel-side change that merely relaxes a version check, changes one
map validation, or turns BPF errors into success would claim an ABI that has not
been demonstrated and could silently install incorrect networking policy. A
complete compatibility port would require identifying and validating the exact
userspace object ABI, verifier/helper behavior, map semantics, cgroup hooks, and
all required Android integration points. No bounded, safe kernel-only fix is
justified by this capture, so no speculative BPF source change was made.

The direct fix belongs in the Android userspace/image integration. Appropriate
options are to use a `netd`/BPF bundle built for this kernel's actual ABI, gate or
disable incompatible BPF loading for this legacy kernel, or port the required
kernel BPF functionality as a separately validated compatibility project. Removing
`reboot_on_failure` can help diagnostics, but is only a temporary workaround and
not a networking fix.

## Previously observed kernel warnings and branch fixes

These messages remain real source issues or compatibility warnings, but the
authoritative archive does not identify them as the reboot trigger:

### Duplicate `sec_powerkey` sysfs device

The secondary PMIC probe attempted to create the already-existing
`/devices/virtual/sec/sec_powerkey` device and reported `-EEXIST`. The active
branch serializes this path and gates creation on `sys_reset_dev == pon`, so only
the owning PON device creates the singleton. This was committed as `1ed1b0d19`.

### Writable `dcam_cal` without a store callback

The `dcam_cal` sysfs attribute was declared writable without a write callback.
The active branch makes it read-only (`0444`) in
`drivers/media/platform/msm/camera_v2/sensor/msm_sensor_driver.c`. The fix was
committed as `3f097d8d2`.

### Dynamic character-major exhaustion

The old allocator exhausted its 254..234 dynamic-major segment and continued
below it. The active branch adds a second 511..384 allocation segment and returns
`-EBUSY` when both segments are exhausted. The change and regression checks were
committed as `de2d8abe4` and `c61f2921f`.

### FocalTech probe mismatch

The FocalTech driver probed while the command line identified an ILITEK 9881 HLT
panel and misleadingly returned `-12`. The active branch safely handles a missing
command-line token and returns `-ENODEV` for a non-matching panel. This was
committed as `e5ac4b1c7`; the focused check is
`scripts/a20s/check-focaltech-probe.py`.

None of these warnings is followed by the explicit init shutdown reason
`reboot,netd1shot-fail` in the authoritative archive.

## Other compatibility findings not promoted to kernel patches

The archive also shows Android-version and recovery-image mismatches, including
invalid init keywords (`load_all_props` and `powerctl`), missing `/vendor` and
`/product` configuration in the recovery context, cgroup/cpuset setup failures,
missing firmware such as `ILITEK_ILI9881h_HLT.bin`, and a missing `/vendor/bin/chre`.
These may require image, vendor, firmware, or device-tree integration work, but
they are secondary to the explicit `netd1shot-fail` reboot and do not justify
inventing kernel resources or bypassing security checks.

## Validation boundary

The branch was clean and synchronized before this documentation-only update. The
existing focused checks passed previously: the FocalTech probe check,
dynamic-major allocator check, power-key ownership assertion,
`dcam_cal` read-only assertion, and `git diff --check`. No full kernel build was
run because this checkout has no root `.config`. Documentation changes cannot
prove a hardware boot; the next meaningful validation is a rebuilt/flashed image
with a userspace BPF bundle selected for the kernel ABI and a complete boot log.
