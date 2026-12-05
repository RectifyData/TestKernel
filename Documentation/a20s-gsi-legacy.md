# Galaxy A20s: KernelSU Next and legacy GSI compatibility

Samsung-derived 4.9.227 baseline. The existing e8bedc92132230962d4bbaca3af56fdaf67a2a80 soft-watchdog fix for TrebleDroid 15 and earlier MTP/module fixes are retained.

KernelSU Next is pinned to v3.4.0-legacy (8af3d4fec33be32fa5d3f8dae4f380fac45bf2cd) as a Git submodule. Manual hooks are used because upstream warns against dynamic kprobe hooks below 5.10 and syscall-table hooks require the newer syscall ABI. Hooks use the pinned release interfaces, including native/compat exec paths, init reads, stat, reboot and input safe-mode handling.

Build with `bash build_kernel.sh` after providing Samsung-compatible toolchains and DTC (CROSS_COMPILE, REAL_CC, DTC_EXT). The default GSI profile enables process cgroups and ARM64 BPF JIT, retaining binder, ashmem, PSI, ext4, overlayfs and FUSE. Set GSI_PROFILE=0 for the base configuration. This is an experimental config profile, not a BPF feature backport. No additional SELinux relaxation or module-signature changes are made.

- Android 15: existing device-specific watchdog fix retained; GSI-side policy compatibility required.
- Android 16: community reports a TrebleDroid build running on A207M/DS with a modified kernel and compatible policy; modern BPF userspace may require legacy adaptations.
- Android 17: experimental only; no complete boot verification. Modern BPF APIs, vendor HALs, VINTF, SELinux, fstab, and vendor-ramdisk compatibility can still be blockers. The GSI profile enables the in-tree EROFS driver, but image compatibility and runtime mounting still require device testing. See [the A20s boot-log review](a20s-boot-log-review.md) for the current ramoops findings.

References: https://github.com/GalaxyA20s/android_kernel_samsung_a20s ; https://github.com/TrebleDroid/treble_experimentations/wiki/Samsung-Galaxy-A20s ; https://github.com/KernelSU-Next/KernelSU-Next/tree/v3.4.0-legacy

Before flashing, compile and verify the configuration, keep a known-good boot image, repack using the matching device boot image, and test boot, ADB, radio, Wi-Fi, audio, camera, suspend and root approval/denial. Capture logcat, dmesg and pstore for failures. Source changes alone do not establish a bootable kernel.
