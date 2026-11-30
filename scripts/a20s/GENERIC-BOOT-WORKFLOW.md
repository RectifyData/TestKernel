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
