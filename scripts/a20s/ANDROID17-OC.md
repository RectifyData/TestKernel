# A20s Android 17 / experimental clock bring-up

Based on Linux 4.9.227; retains the original A20s DT and existing KernelSU/GSI profile. Android 17 boot is not certified. The ARM64-only MADV_WIPEONFORK/KEEPONFORK implementation adapts upstream Linux commit d2cd9ede6e193dd7d88b6d27399e96229a551b19 (Rik van Riel), including real fork-time zeroing instead of a success-only stub. Non-ARM64 returns EINVAL. Run the supplied test on the actual device after boot.

## CPU
Default: unchanged. Experimental opt-in kernel command-line argument `a20s.oc=1` applies only to SDM450 speed bin 6 and an exact stock 1804.8 MHz CPU / 721.92 MHz CCI clock plan. Target 1843.2 MHz CPU / 737.28 MHz CCI; no overvoltage or thermal bypass. The existing cpufreq table and clock rounding advertise the new maximum if supported. This is not stability tested. Keep known-good boot backup, never enable before Android 17 baseline boot validation, and remove the argument/restore boot if unstable. The release installer does not automatically add the argument. Other silicon bins remain stock. CPU and CCI are not physical DRAM clocks.

## DDR
The existing qcom,devbw and SPDM drivers submit bandwidth votes to firmware, not a programmable DRAM PLL. No fabricated DDR frequency or voltage table. Use the read-only diagnostic below to distinguish available bandwidth states and CPU rates. A real RAM overclock needs verified firmware DDR frequency/training support; it is not implemented here.

## Android 17 remaining blockers
See https://dev.to/gde/android-17-on-a-49-kernel-lineageos-240-on-the-pixel-3a-1mok and https://github.com/qcom-toolbox/EVOLUTION-X-DANDELION-17/blob/main/README.md for other legacy-device reports, not A20s compatibility proof. Stock Android 17 GSI may still require matching userspace changes for bpfloader/netd/Connectivity, fscrypt, native zygote capabilities, vendor ION policy, gralloc and VNDK/HAL compatibility. The reported Pixel cgroup reference-count patch is not directly applicable: this source has no cgroup_bpf_get reference API, so do not insert that call alone. No kernel version spoofing. Test Android 17 separately from OC. Collect logcat -b all, dmesg, pstore, and getprop sys.boot_completed. Do not claim boot compatibility until tested on SM-A207M/F.

## Normal cooling ceiling
The explicit alias `a20s.oc=1843200` selects the existing experimental 1843.2 MHz cap only for the matching SDM450 speed-bin 6 plan. No higher values are accepted; unsupported bins or mismatched plans stay stock. This is a conservative trial ceiling, not a proven safe frequency. Stock 1804.8 MHz remains the rated ceiling for that plan. No voltage increase, thermal bypass or external cooling is required by the design. No physical DDR overclock is claimed. `clock-report.sh` now also reads thermal zones and trip points; no sysfs writes. Validate CPU frequency and stability before treating even this small increase as reliable.
