# Galaxy A20s recovery ramoops review (4.9.195)

## Scope and identity

The supplied capture identifies a Samsung SM-A207M recovery image running
Linux 4.9.195-perf+ on Qualcomm SDM450 / PMI632. It identifies board ID
S86119BA1, hardware revision MP1.0, and panel
`qcom,mdss_dsi_ili9881h_hlt_hdp_video`. It is a recovery-kernel capture,
not a runtime log from the current 4.9.227 `a20s-modern-backports` build.

The capture ends during early boot. It contains no conclusive kernel panic,
fatal exception, Oops, or kernel stack dump. It therefore does not prove a
kernel panic or establish the result of a complete Android boot.

## Follow-up capture (4.9.227 recovery image)

The follow-up archive contains `kernel.txt`, `last_kmsg.txt`, `logcat.txt`,
`recovery.log`, and a console ramoops capture. Its kernel identifies itself as
`4.9.227-perf+`; the boot command line and TWRP properties contain
`androidboot.boot_recovery=1`. The device reaches TWRP and remains alive for
about 3897 seconds. Recovery then requests `sys.powerctl='reboot,'`, init
performs an orderly shutdown, and the PMIC reports `PS_HOLD (MSM controlled
shutdown)`. There is no panic, Oops, watchdog bite, or kernel call trace.

This is therefore a recovery/userspace-initiated reboot, not evidence that a
kernel restart path failed. The archive also contains expected recovery-image
compatibility errors (for example, recovery fstab/property parsing and
missing firmware files) and non-fatal platform probe errors. They do not
justify changing the kernel's device tree, TrustZone memory permissions, or
vendor firmware without a normal-boot capture.

## Source fix applied to 4.9.227

The FocalTech FT8006P SPI driver searched the kernel command line for
`ft8006p_` and returned `-ENOMEM` when that token was absent or named a
different panel. This is not an allocation failure. In this capture, the
active panel is the ILITEK 9881 HLT panel, and the ILITEK driver subsequently
identifies its controller.

The 4.9.227 branch now returns `-ENODEV` for both FocalTech panel-filter
mismatches and logs a safe placeholder when the command-line token is absent.
This prevents a non-matching FocalTech driver from being reported as an
out-of-memory failure. A CI regression check covers both mismatch paths.

## Findings already handled by the 4.9.227 branch

The duplicate global `sec_powerkey` device seen in the older log is already
guarded in `drivers/input/misc/qpnp-power-on.c`: creation is serialized with
a mutex and only occurs while the singleton device pointer is empty. The
older 4.9.195 log predates that branch implementation. The follow-up capture
still reports the duplicate during an image built outside the current source
state, so the branch now additionally gates creation on
`sys_reset_dev == pon`, making ownership explicit rather than relying only on
the singleton pointer. This is a warning cleanup and does not explain the
recovery-requested reboot.

## Dynamic char-major exhaustion (fixed)

The capture contains ten warnings of the form
`CHRDEV "tzic" major number 233 goes below the dynamic allocation range`
(`tzic`, `icnss`, `esbmon`, `ttyGS`, `rmnet_cprl`, `fpsensor`, `jpeg0`, `b4`
and `sensors`).  They are not device failures, but they show that the legacy
4.9 allocator ran out of dynamically assigned char majors: the only free
segment was 254..234, so after 21 drivers registered with major 0 the
allocator continued at 233, 232, ... 224 and warned on every allocation.

`fs/char_dev.c` now uses the modern two-segment allocator.  When 254..234 are
exhausted it continues at 511..384 instead of walking below the legacy
segment, and it fails cleanly with `-EBUSY` once both segments are full.  The
range definitions live in `include/linux/fs.h` (`CHRDEV_MAJOR_MAX`,
`CHRDEV_MAJOR_DYN_END`, `CHRDEV_MAJOR_DYN_EXT_START`,
`CHRDEV_MAJOR_DYN_EXT_END`).  `scripts/a20s/check-chrdev-majors.py` verifies
both the source wiring and the allocation order.

Static majors are unaffected: `register_chrdev()`/`register_chrdev_region()`
with an explicit major keeps working exactly as before, and a dynamic
allocation avoids any major that is already registered.  As in upstream, a
static major registered in 384..511 after that segment has been handed out
will fail with `-EBUSY`, so drivers on this board should keep using either
major 0 or the legacy static ranges.

## Warnings not changed without matching hardware evidence

- Missing `vbif_nrt_phys` and `dsi_phy_regulator` resources are optional
  mapping paths in the current MDSS drivers. The driver logs and continues
  when those optional resources are absent. Adding made-up register ranges
  would be unsafe.
- Missing DSI timing-switch, idle, low-power, and post-panel-on command
  properties are not sufficient evidence of a broken panel. Those commands
  are panel-specific and must come from the exact panel specification or
  matching vendor device tree.
- The VFE fuse resource is optional in the inspected VFE47 path; the driver
  uses a default hardware limit when no fuse resource is available.
- Camera EEPROM probe errors require the exact sensor/module population and
  matching device-tree nodes. Disabling EEPROM probing or inventing sensor
  addresses can break camera calibration and is not justified by this log.
- SCM / hypervisor memory-assignment failures must be reconciled with the
  matching TrustZone firmware and memory-sharing policy. The kernel must not
  bypass those permission checks or make protected memory broadly accessible.
- The `adv_vreg` GPIO request failure and denied SPMI write require the
  actual board GPIO/PMIC mapping and a matching hardware revision. The GPIO
  or PMIC access must not be guessed or forced.
- `dcam_cal` is present in the current branch and is already read-only
  (`drivers/media/platform/msm/camera_v2/sensor/msm_sensor_driver.c`), so the
  writable-without-store warning cannot occur there. The `fsync_enabled`
  module parameter and the Samsung touch-gesture allocation path shown in
  this older image have no matching source implementation in the current
  4.9.227 branch; they cannot be repaired safely by inventing replacement
  sysfs nodes or allocating dummy devices.

## Validation boundary

The FocalTech change is covered by a source-level regression check and the
branch's GitHub Actions build workflow. A successful compile does not prove
that the 4.9.195 recovery image or a complete Android system boots. The
unresolved items above require the original 4.9.195 kernel source and, where
noted, the exact A207M board DT/vendor firmware and a complete boot capture.
