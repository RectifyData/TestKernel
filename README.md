# Dynamic device boot patch workflow

Only one GitHub Actions input: the branch containing boot.img. The workflow
reads the Android header, extracts the gzip ARM64 Image and embedded IKCONFIG,
detects the Linux release/compiler, and resolves the source commit from the
kernel Git suffix when available. It never guesses source from kernel version.

Optional device.json: source_repo (public GitHub owner/repo), source_commit
(exact commit or resolvable hash), boot_sha256, boot_partition_bytes,
enable_emulation (default false). If the dump lacks a Git suffix, exact source
metadata is required. If IKCONFIG is absent, provide kernel.config. Without
partition size metadata, the original dump length is a conservative limit.

KernelSU Next is resolved per run: Linux below 5.10 selects upstream legacy
HEAD, >=5.10 selects latest stable release tag. The exact upstream commit is
recorded. This is not a universal kernel backport: generic emulator code needs
legacy-compatible ARM64 trap/FPSIMD interfaces, and legacy KSU needs compatible
manual hooks. A newer legacy commit can require additional compatibility fixes.
If unsupported, the run fails instead of substituting old KSU or another kernel.

The automatic builder uses original config plus emulator/KSU switches,
detects GCC 4.9 or Clang, builds Image, and preserves original gzip trailer
(appended device DTBs). Optional build-patched-kernel.sh receives KERNEL_SOURCE,
OUTPUT_DIR, DEVICE_PLAN, KSU_TRACK, KSU_COMMIT and KERNEL_COMPILER, and must
produce kernel, kernel.config and vmlinux without replacing selected KSU.
It must handle device-specific toolchains and hook backports as necessary.
No automatic flashing; signed/unknown boot layouts are rejected. See main
workflow. SME is excluded. Kernel boot and root access need device testing.

## Translator-only device catalog

See [50 translator device profiles](DEVICES.md). These profiles are exclusively for translator source lookup; KernelSU Next selection is independent, including for unlisted devices. Name the selected branch after a device codename (or `device/<codename>` or `dump/<codename>`) for source repository detection. Profiles are candidates, not individually verified builds. Exact source/config and compatibility checks remain mandatory.

## Conservative translator policy

Runtime activation is OFF by default. To request experimental activation, device.json must include the exact original boot_sha256, actual boot_partition_bytes, enable_emulation=true and accept_experimental_translator=true. Existing boot flags, native SVE/SME, incompatible source interfaces, conflicting emulator sources, protected configuration changes, and failed host tests abort the build. The catalog is only a source lookup, not permission to enable the emulator. Even after checks, no physical boot or complete instruction semantics are certified.
