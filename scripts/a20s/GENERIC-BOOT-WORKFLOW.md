# Dynamic device boot image workflow

Open Actions → Patch device boot image → Run workflow. Select main for the
workflow and enter the branch containing boot.img. No other UI inputs.

The workflow detects boot header, gzip ARM64 kernel release and compiler,
recovers embedded IKCONFIG and resolves the original Git commit from the
kernel banner. It resolves KernelSU Next upstream on every run: legacy HEAD
for kernels below 5.10 and latest stable release for newer kernels, then
records the exact commit and verifies built-in kernel symbols. It never
silently falls back to an older KernelSU revision.

A dump without source identification or embedded config needs optional
device.json and/or kernel.config. A device-specific build adapter is optional
for supported automatic builds, mandatory where toolchain or hook integration
cannot be inferred. See [generic-patches](https://github.com/RectifyData/test/tree/generic-patches).
Unsupported trap APIs, signed boot images, unmatched source, missing legacy
hooks or compilation errors stop the workflow. No device flashing or confirmed
bootability. Successful outputs are uploaded and published as a prerelease.

## Translator-only device profiles

The [device catalog](https://github.com/RectifyData/test/blob/generic-patches/DEVICES.md) lists 50 candidate devices for MOPS/SVE/SVE2 translator patching only. KernelSU Next is selected independently of this catalog and is not restricted to these devices. Name your dump branch after the device codename, for example `device/a20s` or `device/beyond2lte`. The workflow automatically selects the mapped source repository, still requiring exact source commit/configuration and compatible KernelSU hooks. None of the new profiles has been individually compiled or boot-tested.

## Conservative translator activation

The translator is disabled at runtime by default. Explicit activation requires `enable_emulation: true`, `accept_experimental_translator: true`, the original `boot_sha256`, and actual `boot_partition_bytes` in device.json. Existing translator flags, native SVE/SME, conflicting sources, protected configuration changes or failed tests halt the workflow. Releases include config-diff.json and are experimental; no hardware compatibility is certified. Keep your original boot image for recovery. KernelSU selection remains independent.
