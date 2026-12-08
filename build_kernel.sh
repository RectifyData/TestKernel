#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
root="$PWD"
check_only=0
case "$#:${1:-}" in
  0:) ;;
  1:--check-config) check_only=1 ;;
  *) echo "Usage: $0 [--check-config]" >&2; exit 2 ;;
esac
export ARCH=arm64
out="${OUT_DIR:-$root/out}"
mkdir -p "$out"
out="$(cd "$out" && pwd)"
git submodule update --init -- KernelSU-Next vendor/wireguard-linux-compat drivers/staging/prima
prima_src="$root/drivers/staging/prima"
test -f "$prima_src/Kbuild" && test -f "$prima_src/CORE/HDD/src/wlan_hdd_main.c"
python3 scripts/a20s/patch-prima-bt-sco.py "$prima_src"
test "$(git -C KernelSU-Next rev-parse HEAD)" = "8af3d4fec33be32fa5d3f8dae4f380fac45bf2cd"
# Official v3.4.0 manager build 33294 matches this pinned legacy commit.
# Upstream Kbuild supports explicit overrides, avoiding tag loss in shallow builds.
export KSU_VERSION_OVERRIDE=33294
export KSU_VERSION_TAG_OVERRIDE=v3.4.0-legacy
test -f drivers/kernelsu/Kconfig
cross="${CROSS_COMPILE:-$root/toolchain/gcc/linux-x86/aarch64/aarch64-linux-android-4.9/bin/aarch64-linux-android-}"
clang="${REAL_CC:-$root/toolchain/llvm-arm-toolchain-ship/10.0/bin/clang}"
dtc="${DTC_EXT:-$root/tools/dtc}"
jobs="${JOBS:-8}"
args=( -C "$root" O="$out" ARCH=arm64 CROSS_COMPILE="$cross" REAL_CC="$clang" CLANG_TRIPLE=aarch64-linux-gnu- DTC_EXT="$dtc" CONFIG_BUILD_ARM64_DT_OVERLAY=y LOCALVERSION= )
make "${args[@]}" a20s_eur_open_defconfig
case "${GSI_PROFILE:-1}" in
  0) ;;
  1) scripts/kconfig/merge_config.sh -m -O "$out" "$out/.config" arch/arm64/configs/a20s_gsi.config
     make "${args[@]}" olddefconfig
     while IFS= read -r setting; do
       [[ "$setting" == CONFIG_*=* || "$setting" == "# CONFIG_"*" is not set" ]] || continue
       grep -Fxq "$setting" "$out/.config" || { echo "Missing GSI config: $setting" >&2; exit 1; }
     done < arch/arm64/configs/a20s_gsi.config ;;
  *) echo "GSI_PROFILE must be 0 or 1" >&2; exit 2 ;;
esac
# Keep the real release by default: newer Android loaders may select unsupported ABIs.
# Version spoofing is an explicitly requested diagnostic experiment only.
case "${ANDROID_61_COMPAT:-0}" in
  1) scripts/config --file "$out/.config" -d A20S_ANDROID_510_UTS_COMPAT
     scripts/config --file "$out/.config" -e A20S_ANDROID_61_UTS_COMPAT ;;
  0) scripts/config --file "$out/.config" -d A20S_ANDROID_61_UTS_COMPAT ;;
  *) echo "ANDROID_61_COMPAT must be 0 or 1" >&2; exit 2 ;;
esac
case "${ANDROID_510_COMPAT:-0}" in
  1) [[ "${ANDROID_61_COMPAT:-0}" == 0 ]] || { echo "ANDROID_510_COMPAT and ANDROID_61_COMPAT are mutually exclusive" >&2; exit 2; }
     scripts/config --file "$out/.config" -d A20S_ANDROID_61_UTS_COMPAT
     scripts/config --file "$out/.config" -e A20S_ANDROID_510_UTS_COMPAT
     if [[ -n "${ANDROID_510_RELEASE:-}" ]]; then
       scripts/config --file "$out/.config" --set-str A20S_ANDROID_510_UTS_RELEASE "$ANDROID_510_RELEASE"
     fi ;;
  0) scripts/config --file "$out/.config" -d A20S_ANDROID_510_UTS_COMPAT ;;
  *) echo "ANDROID_510_COMPAT must be 0 or 1" >&2; exit 2 ;;
esac
make "${args[@]}" olddefconfig
if [[ "${ANDROID_510_COMPAT:-0}" == 1 ]]; then
  grep -Fxq CONFIG_A20S_ANDROID_510_UTS_COMPAT=y "$out/.config"
  spoofed="$(sed -n 's/^CONFIG_A20S_ANDROID_510_UTS_RELEASE="\(.*\)"$/\1/p' "$out/.config")"
  [[ "$spoofed" =~ ^5\.10(\.|$) ]] || { echo "ANDROID_510_COMPAT release must start with 5.10: $spoofed" >&2; exit 1; }
  (( ${#spoofed} <= 63 )) || { echo "ANDROID_510_COMPAT release exceeds the 63-byte utsname limit" >&2; exit 1; }
fi
for setting in CONFIG_ZRAM=y CONFIG_ZRAM_WRITEBACK=y CONFIG_ZRAM_WRITEBACK_MAX_MIB=3072 CONFIG_SWAP=y; do
  grep -Fxq "$setting" "$out/.config" || { echo "Missing ZRAM setting: $setting" >&2; exit 1; }
done
grep -Fxq CONFIG_MODVERSIONS=y "$out/.config" || { echo "Missing module ABI CRC support" >&2; exit 1; }
grep -Fxq CONFIG_PRONTO_WLAN=m "$out/.config" || { echo "A20s Pronto WLAN must be built as a loadable module" >&2; exit 1; }
# Match the vermagic embedded in vendor_samsung_a20s/lib/modules/pronto_wlan.ko.
grep -Fxq 'CONFIG_LOCALVERSION="-perf-22853213"' "$out/.config" || { echo "WLAN vendor module release mismatch in kernel config" >&2; exit 1; }
grep -Fxq '# CONFIG_LOCALVERSION_AUTO is not set' "$out/.config" || { echo "Unexpected automatic kernel localversion suffix" >&2; exit 1; }
grep -Fxq CONFIG_CNSS_GENL=y "$out/.config" || { echo "Missing CLD80211 netlink support required by the A20s vendor WLAN stack" >&2; exit 1; }
for setting in CONFIG_WCNSS_CORE=y CONFIG_WCNSS_CORE_PRONTO=y CONFIG_WCNSS_MEM_PRE_ALLOC=y CONFIG_CLD_LL_CORE=y CONFIG_CNSS_UTILS=y; do
  grep -Fxq "$setting" "$out/.config" || { echo "Missing A20s WCNSS/WLAN setting: $setting" >&2; exit 1; }
done
grep -Fxq CONFIG_KSU=y "$out/.config"
grep -Fxq CONFIG_KSU_MANUAL_HOOK=y "$out/.config"
# Normal Android init must be allowed to enable SELinux enforcement.
# Locked permissive mode is an explicitly selected diagnostic profile only.
case "${SELINUX_BRINGUP:-0}" in
  0) scripts/config --file "$out/.config" -d SECURITY_SELINUX_GSI_PERMISSIVE
     make "${args[@]}" olddefconfig
     grep -Fxq '# CONFIG_SECURITY_SELINUX_GSI_PERMISSIVE is not set' "$out/.config" ;;
  1) scripts/config --file "$out/.config" -e SECURITY_SELINUX_GSI_PERMISSIVE
     make "${args[@]}" olddefconfig
     grep -Fxq CONFIG_SECURITY_SELINUX_GSI_PERMISSIVE=y "$out/.config" ;;
  *) echo "SELINUX_BRINGUP must be 0 or 1" >&2; exit 2 ;;
esac
if [[ "${GSI_PROFILE:-1}" == 1 ]]; then
  for symbol in ARCH_SUPPORTS_UPROBES UPROBE_EVENT UPROBES; do
    grep -Fxq "CONFIG_${symbol}=y" "$out/.config" || { echo "Missing CONFIG_${symbol}" >&2; exit 1; }
  done
fi
for symbol in MODVERSIONS SECURITY_SELINUX SECURITY_SELINUX_DEVELOP BLK_CGROUP CFQ_GROUP_IOSCHED BLK_DEV_THROTTLING OVERLAY_FS TMPFS TMPFS_POSIX_ACL TMPFS_XATTR BPF BPF_SYSCALL BPF_JIT CGROUP_BPF NETFILTER_XT_MATCH_BPF NET_CLS_BPF NET_ACT_BPF XDP_SOCKETS LWTUNNEL LWTUNNEL_BPF BPF_STREAM_PARSER NET_SOCK_MSG KPROBES KPROBE_EVENT PROBE_EVENTS BPF_EVENTS ANDROID_BINDER_IPC ASHMEM PSI MEMCG CGROUPS CGROUP_PIDS SECCOMP SECCOMP_FILTER EXT4_FS EXT4_FS_SECURITY EXT4_FS_POSIX_ACL FS_ENCRYPTION DM_CRYPT ION ION_MSM SYNC_FILE USB_CONFIGFS USB_CONFIGFS_F_FS USB_CONFIGFS_F_MTP USB_CONFIGFS_F_PTP COMPAT; do
  if [[ "${GSI_PROFILE:-1}" == 0 && "$symbol" == CGROUP_PIDS ]]; then continue; fi
  grep -Fxq "CONFIG_$symbol=y" "$out/.config" || { echo "Missing CONFIG_$symbol" >&2; exit 1; }
done
for symbol in SECURITY_DEFEX UH UH_RKP UH_LKMAUTH RKP RKP_CFP RKP_KDP SECURITY_DSMS PROCA FIVE ALWAYS_ENFORCE; do
  if grep -Eq "^CONFIG_${symbol}=(y|m)$" "$out/.config"; then
    echo "Unexpected active CONFIG_$symbol" >&2
    exit 1
  fi
done
grep -Fxq 'CONFIG_ANDROID_BINDER_DEVICES="binder,hwbinder,vndbinder"' "$out/.config"
# Android 17 NetBpfLoad writes this sysctl before loading tethering programs.
grep -Fq '.procname	= "bpf_jit_kallsyms"' "$root/net/core/sysctl_net_core.c" || {
  echo "Missing /proc/sys/net/core/bpf_jit_kallsyms implementation" >&2
  exit 1
}
python3 scripts/a20s/kernel-capabilities.py "$out/.config" "$out/kernel-capabilities.json"
if (( check_only )); then
  echo "Verified A20s kernel configuration: $out/.config"
  exit 0
fi
command -v "${cross}gcc" >/dev/null || { echo "Missing GCC: ${cross}gcc" >&2; exit 1; }

command -v "$dtc" >/dev/null || { echo "Missing DTC: $dtc" >&2; exit 1; }
for patch in "$root/scripts/a20s/ksu-4.9.patch" "$root/scripts/a20s/ksu-audit.patch"; do
  if ! git -C KernelSU-Next apply --reverse --check "$patch" 2>/dev/null; then
    git -C KernelSU-Next apply --check "$patch"
    git -C KernelSU-Next apply "$patch"
  fi
done
make "${args[@]}" security/selinux/
make -j"$jobs" "${args[@]}" drivers/kernelsu/ KSU_VERSION_OVERRIDE="$KSU_VERSION_OVERRIDE" KSU_VERSION_TAG_OVERRIDE="$KSU_VERSION_TAG_OVERRIDE"
make -j"$jobs" "${args[@]}" KSU_VERSION_OVERRIDE="$KSU_VERSION_OVERRIDE" KSU_VERSION_TAG_OVERRIDE="$KSU_VERSION_TAG_OVERRIDE"
# Keep the WLAN module tied to this exact output tree and its Module.symvers.
make -j"$jobs" "${args[@]}" modules
test -s "$out/arch/arm64/boot/Image"
test -s "$out/drivers/staging/prima/wlan.ko" || { echo "Pronto WLAN module was not built" >&2; exit 1; }
# Confirm the linked kernel, not merely its Makefile output.
"${cross}nm" "$out/vmlinux" > "$out/ksu-symbols.txt"
for sym in kernelsu_init ksu_handle_sys_reboot ksu_handle_setresuid; do
  grep -Eq "[[:space:]]$sym$" "$out/ksu-symbols.txt" || { echo "Missing linked symbol: $sym" >&2; exit 1; }
done
LC_ALL=C strings "$out/vmlinux" > "$out/ksu-strings.txt"
grep -Fxq v3.4.0-legacy "$out/ksu-strings.txt"
grep -Eq -- "-DKSU_VERSION=33294([[:space:]]|$)" "$out/drivers/kernelsu/supercall/.dispatch.o.cmd"
rm -f "$out/ksu-symbols.txt" "$out/ksu-strings.txt"
printf 'KernelSU-Next v3.4.0-legacy (33294)\n' > "$out/ksu-version.txt"
echo "Kernel image: $out/arch/arm64/boot/Image"
