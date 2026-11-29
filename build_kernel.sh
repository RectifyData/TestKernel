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
git submodule update --init -- KernelSU-Next vendor/wireguard-linux-compat
test "$(git -C KernelSU-Next rev-parse HEAD)" = "e5f5ec998de88b9fc43c62cff8f7ae12d3f4800a"
# Use the exact upstream Legacy version formula; never report a fabricated release.
if [[ "$(git -C KernelSU-Next rev-parse --is-shallow-repository)" == true ]]; then
  git -C KernelSU-Next fetch --unshallow origin
fi
git -C KernelSU-Next fetch --tags origin
count="$(git -C KernelSU-Next rev-list --count HEAD)"
[[ "$count" =~ ^[0-9]+$ && "$count" -gt 0 ]]
export KSU_VERSION_OVERRIDE=$((30000 + count + 289))
export KSU_VERSION_TAG_OVERRIDE="$(git -C KernelSU-Next describe --tags --abbrev=0 HEAD)"
test -n "$KSU_VERSION_TAG_OVERRIDE"
echo "KernelSU Legacy: $KSU_VERSION_TAG_OVERRIDE ($KSU_VERSION_OVERRIDE), e5f5ec998de88b9fc43c62cff8f7ae12d3f4800a"
test -f drivers/kernelsu/Kconfig
cross="${CROSS_COMPILE:-$root/toolchain/gcc/linux-x86/aarch64/aarch64-linux-android-4.9/bin/aarch64-linux-android-}"
clang="${REAL_CC:-$root/toolchain/llvm-arm-toolchain-ship/10.0/bin/clang}"
dtc="${DTC_EXT:-$root/tools/dtc}"
jobs="${JOBS:-8}"
args=( -C "$root" O="$out" ARCH=arm64 CROSS_COMPILE="$cross" REAL_CC="$clang" CLANG_TRIPLE=aarch64-linux-gnu- DTC_EXT="$dtc" CONFIG_BUILD_ARM64_DT_OVERLAY=y )
make "${args[@]}" a20s_eur_open_defconfig
case "${GSI_PROFILE:-1}" in
  0) ;;
  1) scripts/kconfig/merge_config.sh -m -O "$out" "$out/.config" arch/arm64/configs/a20s_gsi.config
     make "${args[@]}" olddefconfig
     while IFS= read -r setting; do
       [[ "$setting" == CONFIG_*=* || "$setting" == "# CONFIG_"*" is not set" ]] || continue
       if [[ "$setting" =~ ^#\ CONFIG_([A-Za-z0-9_]+)\ is\ not\ set$ ]]; then
         # Kconfig may omit disabled symbols when dependencies are absent.
         if grep -Eq "^CONFIG_${BASH_REMATCH[1]}=" "$out/.config"; then
           echo "Unexpected enabled GSI config: $setting" >&2; exit 1
         fi
       else
         grep -Fxq "$setting" "$out/.config" || { echo "Missing GSI config: $setting" >&2; exit 1; }
       fi
     done < arch/arm64/configs/a20s_gsi.config ;;
  *) echo "GSI_PROFILE must be 0 or 1" >&2; exit 2 ;;
esac
grep -Fxq CONFIG_KSU=y "$out/.config"
grep -Fxq CONFIG_KSU_MANUAL_HOOK=y "$out/.config"
case "${SELINUX_BRINGUP:-1}" in
  1) grep -Fxq CONFIG_SECURITY_SELINUX_GSI_PERMISSIVE=y "$out/.config" ;;
  0) scripts/config --file "$out/.config" -d SECURITY_SELINUX_GSI_PERMISSIVE
     make "${args[@]}" olddefconfig
     grep -Fxq '# CONFIG_SECURITY_SELINUX_GSI_PERMISSIVE is not set' "$out/.config" ;;
  *) echo "SELINUX_BRINGUP must be 0 or 1" >&2; exit 2 ;;
esac
for symbol in SECURITY_SELINUX SECURITY_SELINUX_DEVELOP OVERLAY_FS TMPFS TMPFS_POSIX_ACL TMPFS_XATTR BPF BPF_SYSCALL BPF_JIT CGROUP_BPF NETFILTER_XT_MATCH_BPF NET_CLS_BPF NET_ACT_BPF ANDROID_BINDER_IPC ASHMEM PSI MEMCG CGROUPS CGROUP_PIDS SECCOMP SECCOMP_FILTER EXT4_FS EXT4_FS_SECURITY EXT4_FS_POSIX_ACL FS_ENCRYPTION DM_CRYPT ION ION_MSM SYNC_FILE USB_CONFIGFS USB_CONFIGFS_F_FS USB_CONFIGFS_F_MTP USB_CONFIGFS_F_PTP COMPAT; do
  grep -Fxq "CONFIG_$symbol=y" "$out/.config" || { echo "Missing CONFIG_$symbol" >&2; exit 1; }
done
for symbol in SECURITY_DEFEX UH UH_RKP UH_LKMAUTH RKP RKP_CFP RKP_KDP SECURITY_DSMS PROCA FIVE ALWAYS_ENFORCE; do
  if grep -Eq "^CONFIG_${symbol}=(y|m)$" "$out/.config"; then
    echo "Unexpected active CONFIG_$symbol" >&2
    exit 1
  fi
done
grep -Fxq 'CONFIG_ANDROID_BINDER_DEVICES="binder,hwbinder,vndbinder"' "$out/.config"
python3 scripts/a20s/kernel-capabilities.py "$out/.config" "$out/kernel-capabilities.json"
if (( check_only )); then
  echo "Verified A20s kernel configuration: $out/.config"
  exit 0
fi
command -v "${cross}gcc" >/dev/null || { echo "Missing GCC: ${cross}gcc" >&2; exit 1; }

command -v "$dtc" >/dev/null || { echo "Missing DTC: $dtc" >&2; exit 1; }
python3 scripts/a20s/prepare-ksu-legacy.py KernelSU-Next
make "${args[@]}" security/selinux/
make -j"$jobs" "${args[@]}" drivers/kernelsu/ KSU_VERSION_OVERRIDE="$KSU_VERSION_OVERRIDE" KSU_VERSION_TAG_OVERRIDE="$KSU_VERSION_TAG_OVERRIDE"
# Keep compiling independent translation units after failures to collect all diagnostics.
# A nonzero make exit still prevents packaging and publishing.
make -k -j"$jobs" "${args[@]}" KSU_VERSION_OVERRIDE="$KSU_VERSION_OVERRIDE" KSU_VERSION_TAG_OVERRIDE="$KSU_VERSION_TAG_OVERRIDE"
test -s "$out/arch/arm64/boot/Image"
# Confirm the linked kernel, not merely its Makefile output.
"${cross}nm" "$out/vmlinux" > "$out/ksu-symbols.txt"
for sym in kernelsu_init ksu_handle_sys_reboot ksu_handle_setresuid sys_epoll_pwait2 compat_sys_epoll_pwait2 sys_close_range; do
  grep -Eq "[[:space:]]$sym$" "$out/ksu-symbols.txt" || { echo "Missing linked symbol: $sym" >&2; exit 1; }
done
LC_ALL=C strings "$out/vmlinux" > "$out/ksu-strings.txt"
grep -Fxq "$KSU_VERSION_TAG_OVERRIDE" "$out/ksu-strings.txt"
grep -Eq -- "-DKSU_VERSION=${KSU_VERSION_OVERRIDE}([[:space:]]|$)" "$out/drivers/kernelsu/supercall/.dispatch.o.cmd"
rm -f "$out/ksu-symbols.txt" "$out/ksu-strings.txt"
printf 'KernelSU-Next %s (%s), legacy commit %s\n' "$KSU_VERSION_TAG_OVERRIDE" "$KSU_VERSION_OVERRIDE" "$(git -C KernelSU-Next rev-parse HEAD)" > "$out/ksu-version.txt"
echo "Kernel image: $out/arch/arm64/boot/Image"
