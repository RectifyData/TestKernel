#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
root="$PWD"
export ARCH=arm64
out="${OUT_DIR:-$root/out}"
mkdir -p "$out"
out="$(cd "$out" && pwd)"
git submodule update --init -- KernelSU-Next
test "$(git -C KernelSU-Next rev-parse HEAD)" = "8af3d4fec33be32fa5d3f8dae4f380fac45bf2cd"
test -f drivers/kernelsu/Kconfig
cross="${CROSS_COMPILE:-$root/toolchain/gcc/linux-x86/aarch64/aarch64-linux-android-4.9/bin/aarch64-linux-android-}"
clang="${REAL_CC:-$root/toolchain/llvm-arm-toolchain-ship/10.0/bin/clang}"
dtc="${DTC_EXT:-$root/tools/dtc}"
jobs="${JOBS:-8}"
command -v "${cross}gcc" >/dev/null || { echo "Missing GCC: ${cross}gcc" >&2; exit 1; }
command -v "$clang" >/dev/null || { echo "Missing Clang: $clang" >&2; exit 1; }
command -v "$dtc" >/dev/null || { echo "Missing DTC: $dtc" >&2; exit 1; }
args=( -C "$root" O="$out" ARCH=arm64 CROSS_COMPILE="$cross" REAL_CC="$clang" CLANG_TRIPLE=aarch64-linux-gnu- DTC_EXT="$dtc" CONFIG_BUILD_ARM64_DT_OVERLAY=y )
make "${args[@]}" a20s_eur_open_defconfig
case "${GSI_PROFILE:-1}" in
  0) ;;
  1) scripts/kconfig/merge_config.sh -m -O "$out" "$out/.config" arch/arm64/configs/a20s_gsi.config
     make "${args[@]}" olddefconfig
     for setting in CONFIG_CGROUP_PIDS=y CONFIG_BPF_JIT=y CONFIG_CGROUP_BPF=y; do
       grep -Fxq "$setting" "$out/.config" || { echo "Missing GSI config: $setting" >&2; exit 1; }
     done ;;
  *) echo "GSI_PROFILE must be 0 or 1" >&2; exit 2 ;;
esac
grep -Fxq CONFIG_KSU=y "$out/.config"
grep -Fxq CONFIG_KSU_MANUAL_HOOK=y "$out/.config"
make -j"$jobs" "${args[@]}"
test -s "$out/arch/arm64/boot/Image"
echo "Kernel image: $out/arch/arm64/boot/Image"
