#!/usr/bin/env bash
# Build the A20s Qualcomm Pronto WLAN module against this exact kernel output.
# The upstream driver is pinned; never use a moving branch or a vendor .ko.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
out="${OUT_DIR:-$root/out}"
out="$(cd "$out" && pwd)"
src_root="${PRONTO_SOURCE_DIR:-$root/.work/pronto-wlan}"
repo="https://github.com/EternalX-project/kernel_qcom_msm8953-4.9.git"
revision="4acbe7ff380bad7e063a168b0303e45e3262f3f6"
cross="${CROSS_COMPILE:-$root/toolchain/gcc/linux-x86/aarch64/aarch64-linux-android-4.9/bin/aarch64-linux-android-}"
clang="${REAL_CC:-$root/toolchain/llvm-arm-toolchain-ship/10.0/bin/clang}"
dtc="${DTC_EXT:-$root/tools/dtc}"

for tool in git make awk modinfo modprobe; do
  command -v "$tool" >/dev/null || { echo "Missing required tool: $tool" >&2; exit 1; }
done
test -s "$out/.config" || { echo "Kernel output is not configured: $out" >&2; exit 1; }
test -s "$out/Module.symvers" || { echo "Kernel Module.symvers is missing; build the kernel first" >&2; exit 1; }
test -s "$out/include/config/kernel.release" || { echo "Kernel release file is missing" >&2; exit 1; }
test -x "${cross}gcc" || { echo "Missing cross compiler: ${cross}gcc" >&2; exit 1; }
test -x "$clang" || { echo "Missing clang: $clang" >&2; exit 1; }
test -x "$dtc" || { echo "Missing DTC: $dtc" >&2; exit 1; }

if [[ ! -d "$src_root/.git" ]]; then
  mkdir -p "$(dirname "$src_root")"
  git clone --filter=blob:none --no-checkout "$repo" "$src_root"
fi
git -C "$src_root" fetch --depth=1 origin "$revision"
git -C "$src_root" checkout --detach "$revision"
src="$src_root/drivers/staging/prima"
test -s "$src/Kbuild"
test -s "$src/CORE/HDD/src/wlan_hdd_main.c"

release="$(cat "$out/include/config/kernel.release")"
expected="4.9.227-perf-22853213"
test "$release" = "$expected" || {
  echo "Unexpected kernel release: expected $expected, got $release" >&2
  exit 1
}
grep -Fxq CONFIG_MODVERSIONS=y "$out/.config"
grep -Fxq CONFIG_CFG80211=y "$out/.config" || grep -Fxq CONFIG_CFG80211=m "$out/.config"
grep -Fxq CONFIG_WCNSS_CORE=y "$out/.config"
grep -Fxq CONFIG_WCNSS_CORE_PRONTO=y "$out/.config"

args=(
  O="$out"
  ARCH=arm64
  CROSS_COMPILE="$cross"
  REAL_CC="$clang"
  CLANG_TRIPLE=aarch64-linux-gnu-
  DTC_EXT="$dtc"
  M="$src"
  CONFIG_PRONTO_WLAN=m
  WLAN_ROOT="$src"
  MODNAME=wlan
)
make -C "$root" "${args[@]}" modules

module="$src/wlan.ko"
if [[ ! -s "$module" ]]; then
  module="$(find "$out" -type f -name wlan.ko -print -quit)"
fi
test -n "$module" && test -s "$module" || {
  echo "Pronto build completed without producing wlan.ko" >&2
  exit 1
}

module_release="$(modinfo -F vermagic "$module" | awk '{print $1}')"
test "$module_release" = "$release" || {
  echo "Pronto vermagic mismatch: expected $release, got $module_release" >&2
  exit 1
}
kernel_crc="$(awk '$2 == "module_layout" {print $1; exit}' "$out/Module.symvers")"
module_crc="$(modprobe --dump-modversions "$module" | awk '$2 == "module_layout" {print $1; exit}')"
test -n "$kernel_crc" && test -n "$module_crc" || {
  echo "Unable to extract module_layout CRC from kernel/module" >&2
  exit 1
}
test "$kernel_crc" = "$module_crc" || {
  echo "module_layout CRC mismatch: kernel=$kernel_crc module=$module_crc" >&2
  exit 1
}

dest="$out/a20s-pronto"
mkdir -p "$dest"
install -m 0644 "$module" "$dest/pronto_wlan.ko"
ln -sfn pronto_wlan.ko "$dest/wlan.ko"
printf '%s\n' "$revision" > "$dest/source-revision.txt"
printf '%s\n' "$release" > "$dest/kernel-release.txt"
printf '%s %s\n' "$kernel_crc" module_layout > "$dest/module-layout-crc.txt"
modinfo "$dest/pronto_wlan.ko" > "$dest/module-info.txt"
echo "Built ABI-matched Pronto module: $dest/pronto_wlan.ko"
