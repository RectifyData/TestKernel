#!/system/bin/sh
# Read-only runtime observations. Do not treat output as certification.
set -u
section() { printf '\n=== %s ===\n' "$1"; }
show() {
    if [ -r "$1" ]; then
        printf '%s: ' "$1"
        cat "$1" 2>&1
    else
        printf '%s: unavailable\n' "$1"
    fi
}
section "Boot and kernel"
uname -a
for prop in sys.boot_completed ro.build.version.release ro.product.device ro.crypto.state ro.crypto.type; do
    printf '%s: ' "$prop"; getprop "$prop"
done
section "Filesystem and mount observations"
cat /proc/filesystems
cat /proc/mounts
section "Binder and allocator nodes"
ls -l /dev/binder /dev/hwbinder /dev/vndbinder /dev/binderfs /dev/ion /dev/dma_heap 2>&1
section "CPU masks"
for path in /sys/devices/system/cpu/online /sys/devices/system/cpu/possible /proc/self/status /dev/cpuset/cpus /dev/cpuset/effective_cpus; do
    show "$path"
done
section "Security and BPF"
getenforce 2>&1
ls -ld /sys/fs/bpf /sys/fs/cgroup 2>&1
section "Thermals"
for zone in /sys/class/thermal/thermal_zone*; do
    [ -d "$zone" ] || continue
    show "$zone/type"; show "$zone/temp"
done
section "Kernel log tail (may be restricted)"
dmesg 2>&1 | tail -n 120
section "Android boot-service observations"
logcat -d -t 200 -s vold bpfloader BpfLoader netd installd Zygote 2>&1
echo "OBSERVATION ONLY: no runtime functional tests or boot certification."
