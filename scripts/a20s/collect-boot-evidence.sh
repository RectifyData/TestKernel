#!/usr/bin/env bash
# Read-only evidence capture. Run from the host, in recovery or normal Android.
set -euo pipefail
out="${1:-a20s-boot-evidence-$(date -u +%Y%m%dT%H%M%SZ)}"
command -v adb >/dev/null || { echo 'adb is required' >&2; exit 1; }
adb get-state | grep -Exq 'device|recovery' || { echo 'ADB device not connected' >&2; exit 1; }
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
capture last_kmsg.txt cat /proc/last_kmsg
capture reset_reason.txt cat /proc/reset_reason
capture reserved-memory-nodes.txt ls /proc/device-tree/reserved-memory
# Read all actual ramoops nodes instead of assuming a particular address.
nodes=$(adb shell 'for n in /proc/device-tree/reserved-memory/*; do
    [ -f "$n/compatible" ] || continue
    if tr "\\000" "\\n" < "$n/compatible" | grep -Fxq ramoops; then
        echo "$n"
    fi
done' | tr -d '\r') || nodes=""
if [[ -z "$nodes" ]]; then
    printf 'Unavailable: ramoops device-tree nodes\n' >> "$out/capture-status.txt"
fi
while IFS= read -r node; do
    [[ "$node" =~ ^/proc/device-tree/reserved-memory/[A-Za-z0-9,._@+-]+$ ]] || continue
    name=${node##*/}
    for attr in reg record-size console-size ecc-size ftrace-size pmsg-size; do
        capture "$name-$attr.bin" cat "$node/$attr"
    done
done <<< "$nodes"
echo "Evidence saved to $out (live kernel may be recovery; do not mistake it for system boot)"
