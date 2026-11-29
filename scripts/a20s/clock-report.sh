#!/system/bin/sh
# Read-only; no clock, voltage, governor, or persistent writes.
for p in /sys/devices/system/cpu/cpufreq/policy* /sys/devices/system/cpu/cpu0/cpufreq; do
  [ -d "$p" ] || continue
  echo "=== $p ==="
  for f in scaling_available_frequencies cpuinfo_max_freq scaling_max_freq scaling_cur_freq scaling_governor; do
    [ ! -r "$p/$f" ] || { printf '%s: ' "$f"; cat "$p/$f"; }
  done
done
for p in /sys/class/devfreq/*; do
  [ -d "$p" ] || continue
  case "$p" in *bw*|*ddr*|*bimc*|*spdm*) ;; *) continue;; esac
  echo "=== $p (units driver-specific; not necessarily DDR Hz) ==="
  for f in name available_frequencies cur_freq min_freq max_freq governor; do
    [ ! -r "$p/$f" ] || { printf '%s: ' "$f"; cat "$p/$f"; }
  done
done

echo "=== Thermal readings (kernel units) ==="
for p in /sys/class/thermal/thermal_zone*; do
  [ -r "$p/type" ] && [ -r "$p/temp" ] || continue
  printf '%s ' "$(cat "$p/type")"; cat "$p/temp"
  for t in "$p"/trip_point_*_temp; do
    [ -r "$t" ] || continue
    printf '  %s: ' "${t##*/}"; cat "$t"
  done
done
printf 'Kernel command line: '; cat /proc/cmdline
