# Generic ARM64 emulator patch bundle

This branch contains source patches, not a universal binary patcher. The
workflow on main takes only a dump branch name. The branch must contain:

- boot.img (unwrapped Android boot image)
- device.json with matching source_commit (40-character commit SHA in this
  repository), boot_sha256, boot_partition_bytes, and optionally
  enable_emulation (false by default)
- build-patched-kernel.sh (device-specific build adapter). It receives
  KERNEL_SOURCE and OUTPUT_DIR as environment variables. It must enable
  CONFIG_ARM64_MOPS_EMULATION=y and CONFIG_ARM64_SVE_EMULATION=y, build the
  exact kernel and emit OUTPUT_DIR/kernel and OUTPUT_DIR/kernel.config.
  The kernel payload must match the original kernel format, including
  appended DTBs where applicable. Preserve the device's configuration and
  use the correct toolchain; never transplant an unrelated kernel.

Example device.json:
```json
{"source_commit":"<matching 40-character SHA>","boot_sha256":"<SHA-256 of boot.img>","boot_partition_bytes":33554432,"enable_emulation":false}
```
The size is only an example: use the device's actual boot partition size.

The workflow builds on a fresh checkout, applies the generic source files,
checks both config symbols, and repacks supported unsigned boot v0–v4
images with gzip-compressed ARM64 Image payloads and identical appended
metadata/DTBs. It preserves ramdisk, separate DTB and other parsed sections. It
refuses AVB footers, v4 signatures, unknown vendor trailers, invalid layouts
and mismatched compression. An unlocked bootloader or device-specific
signing may still be required. No flashing or bootability certification.

No matching source = no safe patch. MOPS and SVE/SVE2 remain experimental
subsets; SME is not included. See the kernel's MOPS-EMU.md.
