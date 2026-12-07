# Galaxy A20s boot-log review

## Evidence examined

The supplied console/ramoops capture identifies the running image as Linux
4.9.227-perf+ on AArch64 and reports the Qualcomm SDM450/PMI632 platform.
Android PID 1 starts and processes early-init actions. The capture ends at
approximately 9.32 seconds while init is still processing early-init.

There is no kernel panic, fatal exception, Oops, or kernel stack dump in the
provided excerpt. This does not prove a complete Android boot: the excerpt
ends too early to establish whether userspace later hangs, reboots, or reaches
the launcher.

## Kernel-side warnings to track

- IPA initialization reports that the bus driver is not ready.
- MDSS reports missing resources and device-tree properties, including
  `vbif_nrt_phys`, DSI regulator resources, and panel command properties.
- The FTS touchscreen probe returns `-12` (allocation failure).
- Camera EEPROM probes fail.
- Secure-monitor memory assignment calls return errors.
- The ILITEK touch-controller watchdog operation times out.

These messages need to be correlated with the exact A207M/A207F hardware
revision and its matching device tree/vendor modules. The excerpt alone does
not establish which are fatal to this boot.

## Android bring-up failures

The more direct boot blockers in this capture are in the init/vendor/GSI
integration path:

- libfstab reports unknown `verify` and `encryptable` flags.
- init repeatedly reports that device-mapper targets `system` and `vroot`
  do not exist.
- Vendor init actions attempt to create directories and symlinks directly
  under the root filesystem; these operations fail with
  `Read-only file system`.
- Several expected legacy vendor/ODM ueventd configuration paths are absent.
- apexd disables file-backed mounts after its test mount reports
  `Block device required`.
- aconfigd cannot load vendor platform storage.

Taken together, these point first to a mismatch among the GSI's fstab,
system-as-root/dynamic-partition expectations, and the device's vendor
ramdisk/init scripts. They are not evidence that the kernel itself panicked.
The exact fix must be made in the boot image/vendor ramdisk/fstab or GSI
integration that supplied those files; changing unrelated kernel drivers
would not correct these userspace path and mount failures.

## Source-review fix

The source review found that the cgroup-BPF pre-connect callback functions
existed but were not registered in three protocol initializers. As a result,
the common inet connect paths could not reach those callbacks:

- TCP/IPv4: `tcp_prot` now registers `tcp_v4_pre_connect`.
- TCP/IPv6: `tcpv6_prot` now registers `tcp_v6_pre_connect`.
- UDP/IPv6: `udpv6_prot` now registers `udpv6_pre_connect`.

UDP/IPv4 already registered `udp_pre_connect`. A CI regression check now
verifies all four IPv4/IPv6 TCP/UDP registrations and their expected BPF hook
calls.

The GSI profile also enables EROFS in `arch/arm64/configs/a20s_gsi.config`;
the older compatibility guide's statement that this tree lacks an EROFS
driver was stale.

## Validation boundary

The successful GitHub Actions build proves compilation and the checks in the
workflow, not successful Android boot. Keep the release prerelease until a
full boot is demonstrated. For the next diagnostic capture, collect the
complete boot log through the failure or launcher, plus logcat, dmesg and
pstore. Record the exact device model/revision, GSI build, boot image,
vendor image and fstab used. Do not treat this partial early-init excerpt as
proof of a kernel panic or of a successful boot.
