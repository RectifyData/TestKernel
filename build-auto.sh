#!/bin/bash
set -euo pipefail
root="$(realpath "$KERNEL_SOURCE")"
out="$(realpath "$OUTPUT_DIR")"
plan="$(realpath "$DEVICE_PLAN")"
build="$out/obj"
mkdir -p "$build"
cp "$plan/kernel.config" "$build/.config"
case "$KERNEL_COMPILER" in
 gcc49)
   tc="$RUNNER_TEMP/aarch64-gcc49"
   git init -q "$tc"
   git -C "$tc" fetch --depth=1 https://github.com/LineageOS/android_prebuilts_gcc_linux-x86_aarch64_aarch64-linux-android-4.9 5e030eafe024784a73cdf47e6936ac0dbfc763dc
   git -C "$tc" checkout --detach FETCH_HEAD
   sed -i '1s|^#!/usr/bin/python$|#!/usr/bin/env python3|' "$tc/bin/aarch64-linux-android-gcc"
   tool=(CROSS_COMPILE="$tc/bin/aarch64-linux-android-")
   ;;
 clang) tool=(CC=clang CLANG_TRIPLE=aarch64-linux-gnu- CROSS_COMPILE=aarch64-linux-gnu- LD=ld.lld) ;;
 *) echo 'Unknown original compiler; supply build-patched-kernel.sh' >&2; exit 1 ;;
esac
cfg="$build/.config"
args=(-C "$root" O="$build" ARCH=arm64 HOSTCFLAGS=-fcommon "${tool[@]}")
"$root/scripts/config" --file "$cfg" -e ARM64_MOPS_EMULATION -e ARM64_SVE_EMULATION -e KSU
if [[ "$KSU_TRACK" == legacy ]]; then
  for entry in 'fs/exec.c:ksu_handle_execveat' 'kernel/sys.c:ksu_handle_setresuid' 'kernel/reboot.c:ksu_handle_sys_reboot'; do
    file="${entry%%:*}"; sym="${entry#*:}"
    grep -Fq "$sym" "$root/$file" ||
      { echo "Legacy KernelSU manual hook missing: $entry; supply matching integration" >&2; exit 1; }
  done
  "$root/scripts/config" --file "$cfg" -e KSU_MANUAL_HOOK
else
  "$root/scripts/config" --file "$cfg" -e KPROBES -e EXT4_FS
fi
make "${args[@]}" olddefconfig
for s in ARM64_MOPS_EMULATION ARM64_SVE_EMULATION KSU; do grep -qx "CONFIG_$s=y" "$cfg"; done
make -j"$(nproc)" "${args[@]}" Image
test -s "$build/vmlinux"
test -s "$build/arch/arm64/boot/Image"
gzip -n -c "$build/arch/arm64/boot/Image" > "$out/kernel"
cat "$plan/kernel-trailer.bin" >> "$out/kernel"
cp "$cfg" "$out/kernel.config"
cp "$build/vmlinux" "$out/vmlinux"
