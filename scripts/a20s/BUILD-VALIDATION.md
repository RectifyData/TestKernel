# A20s build validation

Experimental software MOPS emulation is enabled by default; use a20s.mops=0 to disable it. The 108 non-MTE encodings are implemented, but architectural fault/restart correctness and hardware boot are not certified. SETG/MTE is unsupported. No CPU capabilities are advertised artificially. SVE/SVE2 and SME are disabled.

KernelSU Next and the existing 3 GiB ZRAM backing cap are unchanged. ZRAM requires explicit backing storage; see ZRAM-WRITEBACK.md. The default build restores normal SELinux mode switching: Android init may enter enforcing mode when policy permits. The GSI-Test6 failure (`security_setenforce(true): Operation not permitted`, followed by reboot to bootloader) was caused by the previous locked-permissive configuration. The explicit local diagnostic profile `SELINUX_BRINGUP=1` remains available for matching permissive userspace only; it is not used in release builds. Full enforcing-mode boot and policy compatibility remain untested. Runtime manager detection is not verified. The primary standalone flash artifact is A20s-KSU-3.4.0-boot.img: a 64 MiB Android boot header v1 image assembled from Image.gz-dtb with the Samsung A20s compatibility trailer. It targets the normal boot partition only; it is not a recovery.img and contains no recovery ramdisk. Header and trailer checks run in CI, but hardware boot is unverified. Keep a known-good original boot image and check the exact model and bootloader state before flashing.

GSI-Test7: SELinux enforcing transition succeeded, bootstrap APEX and both BoringSSL checks passed. Enable the previously missing blkio controller and CFQ group/throttling policies; the built configuration is checked. An earlier boot in the same ring log failed with netbpfload-missing, but the underlying BPF syscall error was absent. Loader-only rate-limited diagnostics record command and errno without bypassing checks. Latest recorded boot stopped at wait_for_coldboot_done; its cause remains undetermined. No claim of a working Android 16/17 network stack.

ABOV SAR: validate firmware name against its actual 32-byte buffer and validate header/payload size before any flash erase. This does not disable the sensor or supply missing device firmware. Original firmware fallback and watchdog behavior retained. Modern AOSP Network BpfLoader also checks reported kernel version before attempting BPF syscalls (25Q2 requires 5.4); Test7 is 4.9.227. A compatible system loader or a real kernel port/backport is required; no automatic spoof or fake BPF success.

## Local build verification (2026-12-03, branch arena/7b6724eb-testkernel)

Two out-of-tree builds with the 4.9.x Android aarch64 GCC (`make O=... ARCH=arm64`):

| Profile | Config | Objects | Warnings | Result |
| --- | --- | --- | --- | --- |
| defconfig + GSI fragment, kprobes off | `/tmp/build/.config` | 2466 | 0 | `FULL_RC=0` |
| same plus KPROBES, KPROBE_EVENT, PROBE_EVENTS, BPF_EVENTS, `A20S_ANDROID_510_UTS_COMPAT` | `/tmp/build2/.config` | 2565 | 0 | `FULL_RC=0` |

Both produce `vmlinux`, `Image`, `Image.gz`, `Image.gz-dtb`, `System.map` and
6 modules. `build_kernel.sh --check-config` passes on the second profile.

The second profile was built with `KCFLAGS="-Wsizeof-pointer-memaccess
-Wlogical-op"` as the whole-tree compiler bug scan; the defects it found are
listed under "Bug scan" in BACKPORTS.md. The final tree builds with zero
warnings in both profiles. The only `error:` lines in the logs are the
non-fatal `expr: syntax error` messages from `net/wireless/Makefile` when
`PRODUCT_SHIPPING_API_LEVEL` is unset.

Not verified: device boot, `dtbs` (about 100 Qualcomm `.dts` sources are absent
from this checkout), modules loaded at runtime, and the runtime behaviour of
the ported BPF, membarrier, TCP ULP and strparser code.
