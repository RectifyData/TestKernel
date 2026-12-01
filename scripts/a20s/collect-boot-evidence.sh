#!/usr/bin/env bash
# Read-only evidence capture. Run from the host, in recovery or normal Android.
set -euo pipefail
out="${1:-a20s-boot-evidence-$(date -u +%Y%m%dT%H%M%SZ)}"
command -v adb >/dev/null || { echo 'adb is required' >&2; exit 1; }
adb get-state | grep -Fxq device || { echo 'ADB device not connected' >&2; exit 1; }
mkdir "$out"
capture() {
    local name="$1"; shift
    if ! adb exec-out "$@" > "$out/$name" 2>"$out/$name.stderr"; then
        printf 'Unavailable: %s\n' "$name" >> "$out/capture-status.txt"
    fi
}
# Preserve pstore before collecting live-kernel information.
if ! adb pull /sys/fs/pstore "$out/pstore" > "$out/pstore-pull.txt" 2>&1; then
    printf 'Unavailable: pstore\n' >> "$out/capture-status.txt"
fi
capture running-kernel.txt cat /proc/version
capture cmdline.txt cat /proc/cmdline
capture dmesg.txt dmesg
capture iomem.txt cat /proc/iomem
capture config.gz cat /proc/config.gz
capture effective-device-tree.dtb cat /sys/firmware/fdt
capture ramoops-base.bin cat /proc/device-tree/reserved-memory/ramoops@92100000/reg
for attr in record-size console-size ecc-size ftrace-size pmsg-size; do
    capture "ramoops-$attr.bin" cat "/proc/device-tree/reserved-memory/ramoops@92100000/$attr"
done
echo "Evidence saved to $out (live kernel may be recovery; do not mistake it for system boot)"
