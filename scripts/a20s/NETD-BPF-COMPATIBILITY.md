# Android netd bind-BPF compatibility

This note covers the blocked_ports_map / bind4 / bind6 path used by
Android Connectivity. It deliberately separates kernel implementation from
userspace kernel-version overrides.

## What the Treble App switch actually does

In Doze-off's Treble App, Universal legacy-kernel BPF fallback is stored as
key_misc_traffic_indicator. The preference handler writes
persist.sys.phh.traffic_indicator_fallback.

- true or unset: bpfloader and Connectivity use the real kernel release.
- false: both userspace components report BPF kernel version 5.10.239
  for their feature/version checks.

This is a userspace compatibility override. It does not change the running
kernel, add BPF helpers, complete a backport, or prove that a BPF program will
pass the kernel verifier. The app's own preference description warns that
disabling it can break boot or Wi-Fi initialization on unsupported kernels.

The AOSP 25Q2 5.4 version gate is also relaxed to a warning by Doze-off's
GSI patch series. Therefore that upstream gate alone is not a sufficient
explanation for a hang on a Doze-off A17 GSI. The more relevant risk is that
forcing 5.10.239 enables newer BPF feature paths, and one of the actual
programs, maps, helpers, or attach operations may still be unsupported or
incorrectly backported.

The kernel-side ANDROID_510_COMPAT build option is separate: it changes
uname's visible release string. It does not set the Treble App property and
must not be treated as a substitute for runtime BPF support.

## Kernel-side contract

AOSP's block.c defines blocked_ports_map as an ARRAY with int keys,
uint64_t values, and 1024 entries. Its bind4 and bind6 programs read
bpf_sock_addr.user_port and call map_lookup_elem.

TestKernel now checks both halves of that contract:

1. bpf-smoke.c checks the map ABI, then attempts to load a
   BPF_PROG_TYPE_CGROUP_SOCK_ADDR program using that map and helper for both
   BPF_CGROUP_INET4_BIND and BPF_CGROUP_INET6_BIND.
2. check-netd-bind-bpf.py guards the kernel source wiring: program-type
   registration, helper dispatch, user_port verifier access and context
   translation, cgroup context forwarding, IPv4/IPv6 bind hook call sites,
   and required GSI config symbols.

The BPF smoke executable is a target-device runtime test. The GitHub
workflow only syntax-checks it; the static checker verifies source structure.
Neither check proves that the phone's running kernel accepts the programs or
that the complete GSI reaches boot completion.

## Safe interpretation for the SM-A207M

The real kernel release is 4.9.227. Until the bind smoke is executed on this
kernel and the GSI's netbpfload/Connectivity logs show successful loading,
leave the Treble App fallback enabled. Do not treat a successful kernel build,
a successful blocked_ports_map create/update/lookup test, or a 5.10.239
userspace override as proof of complete BPF compatibility.

Relevant implementation references:

- Treble App preference:
  https://github.com/Doze-off/treble_app-doze/blob/64878289cb2fcd166931eb6fb471f34dc03783d3/app/src/main/res/xml/pref_misc.xml
- Treble App property handler:
  https://github.com/Doze-off/treble_app-doze/blob/64878289cb2fcd166931eb6fb471f34dc03783d3/app/src/main/java/me/phh/treble/app/Misc.kt
- Doze-off bpfloader toggle patch:
  https://github.com/Doze-off/patches/blob/990a6160819e52e38d4460b3d5c40e129e777ef8/personal/platform_system_bpf/0004-bpfloader-add-universal-legacy-kernel-BPF-toggle.patch
- Doze-off Connectivity toggle patch:
  https://github.com/Doze-off/patches/blob/990a6160819e52e38d4460b3d5c40e129e777ef8/personal/platform_packages_modules_Connectivity/0019-Connectivity-add-universal-legacy-kernel-BPF-toggle.patch
- Doze-off 25Q2 version-gate relaxation:
  https://github.com/Doze-off/patches/blob/990a6160819e52e38d4460b3d5c40e129e777ef8/personal/platform_packages_modules_Connectivity/0017-fix-missing-bpf-patches-in-los.patch
- AOSP netd blocked-port BPF program:
  https://android.googlesource.com/platform/packages/modules/Connectivity/%2B/cb9ad3af0/bpf_progs/block.c
