# Galaxy A20s recovery ramoops review (4.9.195)

## Scope and identity

The authoritative capture is `/home/ubuntu/upload/console-ramoops-0`. It identifies a Samsung SM-A207M recovery image running Linux
`4.9.195-perf+`, built on May 1, 2021, on Qualcomm SDM450 / PMI632. It identifies board ID
`S86119BA1`, hardware revision `MP1.0`, and the active panel
`qcom,mdss_dsi_ili9881h_hlt_hdp_video`.

The discarded `logs.zip` is not used for any conclusion in this review. In
particular, this document does not treat its later 4.9.227/recovery-userspace
material as a follow-up capture or as evidence about this branch.

The ramoops file ends after early kernel initialization with `No errors
detected`. It contains warnings and nonfatal probe failures, but no kernel
panic, fatal exception, Oops, watchdog crash, or conclusive boot-failure
backtrace. It does not prove that a complete Android boot succeeded or failed.

## Authoritative findings

### Duplicate `sec_powerkey` sysfs device

The secondary PMIC probe attempts to create the already-existing
`/devices/virtual/sec/sec_powerkey` device. The kernel reports
`kobject_add_internal failed ... -EEXIST` and `sec_device_create() Failed ...
-17`, followed by a sysfs warning and call trace through the power-key probe.
This is a duplicate singleton registration warning, not a kernel panic.

The active branch addresses this path in
`drivers/input/misc/qpnp-power-on.c`: creation is serialized and is now gated
by `sys_reset_dev == pon`, so only the owning PON device may create the
singleton. The ownership tightening was committed as `1ed1b0d19`.

### Writable `dcam_cal` attribute without a store callback

The capture reports `Attribute dcam_cal: write permission without 'store'` and
warns in `device_create_file()`, with a call trace through
`samsung_dcam_cal_node_create()`. This is a sysfs attribute-definition bug in
the captured kernel, not a fatal camera initialization exception.

The active branch makes `dcam_cal` read-only (`0444`) and supplies no write
callback in `drivers/media/platform/msm/camera_v2/sensor/msm_sensor_driver.c`.
The fix is recorded in commit `3f097d8d2`.

### Dynamic character-major exhaustion

The capture reports dynamic majors descending from 233 through 224, including
messages such as `CHRDEV "tzic" major number 233 goes below the dynamic
allocation range`. The legacy 4.9 allocator exhausted the 254..234 segment and
continued below it. These warnings show allocator exhaustion; they are not,
by themselves, evidence that any listed device failed to register.

The active branch uses a two-segment dynamic allocator: after 254..234 is
exhausted it allocates from 511..384, then returns `-EBUSY` when both segments
are full. The range definitions are in `include/linux/fs.h`; the allocator
change is `de2d8abe4`, and the regression checks are `c61f2921f`.

### FocalTech probe mismatch

The capture also records a FocalTech probe failure with `-12` while the kernel
command line identifies the active panel as ILITEK 9881 HLT. This is consistent
with a non-active touchscreen driver probing on a device whose active panel is
ILITEK. The captured driver misleadingly reported this panel mismatch as an
allocation failure. The active branch now logs an absent command-line token
safely and returns `-ENODEV` for both an absent token and a non-matching panel,
so the probe is reported as “not this device” rather than out of memory. This
was implemented in `e5ac4b1c7` and is covered by
`scripts/a20s/check-focaltech-probe.py`. No device-tree, firmware, or panel
change is justified solely by this message.

## Warnings not changed without matching hardware evidence

- Missing `vbif_nrt_phys` and `dsi_phy_regulator` resources are optional
  mapping paths in the inspected MDSS drivers. Adding made-up register ranges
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
- The `adv_vreg` GPIO request failure and denied SPMI write require the actual
  board GPIO/PMIC mapping and matching hardware revision. The GPIO or PMIC
  access must not be guessed or forced.
- The touchscreen, camera, and gesture-allocation messages do not identify a
  fatal exception in this capture. They require a matching board configuration
  and a newer, complete boot log before further source changes are warranted.

## Validation boundary

The local allocator regression check passes, the focused power-key ownership
assertion passes, and `git diff --check` passes. A full kernel object build was
not run because this checkout has no root `.config`. The GitHub Actions run
that was previously started for `1ed1b0d19` is not currently queryable through
the repository endpoint, so no CI result is asserted here.

The patches address the concrete source issues visible in this old
4.9.195 capture, but a successful compile or clean ramoops continuation cannot
prove that the patched kernel boots on hardware. Hardware boot success requires
flashing the resulting image and collecting a complete normal-boot or failure
capture from the same device and configuration.
