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
older 4.9.195 log predates that branch implementation.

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
- The `fsync_enabled`, `dcam_cal`, and Samsung touch-gesture allocation
  paths shown in this older image are not present as matching source
  implementations in the current 4.9.227 branch. They cannot be repaired
  safely by inventing replacement sysfs nodes or allocating dummy devices.

## Validation boundary

The FocalTech change is covered by a source-level regression check and the
branch's GitHub Actions build workflow. A successful compile does not prove
that the 4.9.195 recovery image or a complete Android system boots. The
unresolved items above require the original 4.9.195 kernel source and, where
noted, the exact A207M board DT/vendor firmware and a complete boot capture.
