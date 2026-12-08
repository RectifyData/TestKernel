#!/usr/bin/env bash
# Build the A20s Qualcomm Pronto WLAN module against this exact kernel output.
# The driver source is pinned; never reuse the stock vendor .ko.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
out="${OUT_DIR:-$root/out}"
[[ "$out" = /* ]] || out="$root/$out"
out="$(cd "$out" && pwd)"
src_root="${PRONTO_SOURCE_DIR:-$root/.work/opensource/wlan}"
[[ "$src_root" = /* ]] || src_root="$root/$src_root"
repo="https://github.com/EternalX-project/kernel_qcom_msm8953-4.9.git"
revision="4acbe7ff380bad7e063a168b0303e45e3262f3f6"
cross="${CROSS_COMPILE:-$root/toolchain/gcc/linux-x86/aarch64/aarch64-linux-android-4.9/bin/aarch64-linux-android-}"
dtc="${DTC_EXT:-$root/tools/dtc}"
jobs="${JOBS:-$(nproc)}"

for tool in git make awk modinfo modprobe find sha256sum; do
  command -v "$tool" >/dev/null || { echo "Missing required tool: $tool" >&2; exit 1; }
done
test -s "$out/.config" || { echo "Kernel output is not configured: $out" >&2; exit 1; }
test -s "$out/include/config/kernel.release" || { echo "Kernel release file is missing" >&2; exit 1; }
test -s "$out/include/generated/compile.h" || { echo "Kernel compiler identity is missing" >&2; exit 1; }
grep -qi 'gcc version 4.9' "$out/include/generated/compile.h" || {
  echo "Kernel was not built with the expected GCC 4.9 toolchain; refusing a compiler-mismatched module build" >&2
  grep 'LINUX_COMPILER' "$out/include/generated/compile.h" >&2 || true
  exit 1
}
test -x "${cross}gcc" || { echo "Missing cross compiler: ${cross}gcc" >&2; exit 1; }
test -x "$dtc" || { echo "Missing DTC: $dtc" >&2; exit 1; }

release="$(cat "$out/include/config/kernel.release")"
expected="4.9.227-perf-22853213"
test "$release" = "$expected" || {
  echo "Unexpected kernel release: expected $expected, got $release" >&2
  exit 1
}
grep -Fxq CONFIG_MODULES=y "$out/.config"
grep -Fxq CONFIG_MODVERSIONS=y "$out/.config"
grep -Fxq CONFIG_WCNSS_CORE=y "$out/.config"
grep -Fxq CONFIG_WCNSS_CORE_PRONTO=y "$out/.config"
grep -Eq '^CONFIG_CFG80211=(y|m)$' "$out/.config"

if [[ ! -d "$src_root/.git" ]]; then
  mkdir -p "$(dirname "$src_root")"
  git clone --filter=blob:none --no-checkout "$repo" "$src_root"
fi
git -C "$src_root" fetch --depth=1 origin "$revision"
git -C "$src_root" sparse-checkout init --cone
git -C "$src_root" sparse-checkout set drivers/staging/prima
git -C "$src_root" checkout --detach "$revision"
test "$(git -C "$src_root" rev-parse HEAD)" = "$revision"
src="$src_root/drivers/staging/prima"
test -s "$src/Kbuild"
test -s "$src/Kconfig"
test -s "$src/CORE/HDD/src/wlan_hdd_main.c"

# Generate the complete in-tree export CRC table for this exact configured
# kernel. modules_prepare alone does not create Module.symvers with MODVERSIONS.
kernel_args=(
  O="$out"
  ARCH=arm64
  CROSS_COMPILE="$cross"
  CC="${cross}gcc"
  DTC_EXT="$dtc"
  CONFIG_BUILD_ARM64_DT_OVERLAY=y
  LOCALVERSION=
)
make -C "$root" -j"$jobs" "${kernel_args[@]}" modules
test -s "$out/Module.symvers" || {
  echo "Kernel modules target did not generate Module.symvers" >&2
  exit 1
}
kernel_crc="$(awk '$2 == "module_layout" {print $1; exit}' "$out/Module.symvers")"
test -n "$kernel_crc" || {
  echo "module_layout is missing from the kernel Module.symvers" >&2
  exit 1
}

# Build as an external module so the vendor driver cannot silently alter the
# kernel .config or link into vmlinux. The Kbuild emits wlan.ko.
rm -f "$src/wlan.ko" "$src/wlan.o" "$src/wlan.mod.c" "$src/Module.symvers" "$src/modules.order"
module_args=(
  "${kernel_args[@]}"
  M="$src"
  CONFIG_PRONTO_WLAN=m
  CONFIG_PRIMA_WLAN=
  MODNAME=wlan
  WLAN_ROOT="$src"
)
make -C "$root" -j"$jobs" "${module_args[@]}" modules
module="$src/wlan.ko"
test -s "$module" || {
  echo "Pronto module build did not produce $module" >&2
  exit 1
}

module_release="$(modinfo -F vermagic "$module" | awk '{print $1}')"
test "$module_release" = "$release" || {
  echo "Pronto vermagic mismatch: expected $release, got $module_release" >&2
  exit 1
}
module_crc="$(modprobe --dump-modversions "$module" | awk '$2 == "module_layout" {print $1; exit}')"
test -n "$module_crc" || {
  echo "Unable to read module_layout CRC from $module" >&2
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
sha256sum "$dest/pronto_wlan.ko" > "$dest/SHA256SUMS"
echo "Built ABI-matched A20s Pronto module: $dest/pronto_wlan.ko"
