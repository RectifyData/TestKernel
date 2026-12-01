#!/system/bin/sh
# Explicit pre-swap configuration, never partition/format/reset/disable swap.
set -eu
fail() { echo "ZRAM writeback: $*" >&2; exit 1; }
[ "$#" -eq 2 ] && [ "$1" = "--attach" ] || fail "Usage: $0 --attach /dev/block/by-name/zram_writeback"
[ "$(id -u)" = 0 ] || fail "Root required"
case "$2" in
  /dev/block/by-name/zram_writeback|/dev/block/bootdevice/by-name/zram_writeback) ;;
  *) fail "Only a separately provisioned partition named zram_writeback is accepted" ;;
esac
backing="$(readlink -f "$2")"
[ -b "$backing" ] || fail "Dedicated backing partition missing"
name="${backing##*/}"
sys="/sys/class/block/$name"
[ -f "$sys/partition" ] || fail "Not a physical partition"
[ "$(cat "$sys/ro")" = 0 ] || fail "Backing partition is read-only"
[ "$(cat "$sys/size")" = 6291456 ] || fail "Backing partition must be exactly 3072 MiB"
dev="$(cat "$sys/dev")"
if awk -v d="$dev" '$3==d {found=1} END {exit !found}' /proc/self/mountinfo; then fail "Backing partition mounted"; fi
for holder in "$sys"/holders/*; do [ ! -e "$holder" ] || fail "Backing partition has holders"; done
while read -r path rest; do
  [ "$path" = Filename ] && continue
  [ "$(readlink -f "$path" 2>/dev/null || true)" != "$backing" ] || fail "Backing partition is active swap"
done < /proc/swaps
z=/sys/block/zram0
for attr in initstate backing_dev writeback_limit writeback_limit_enable; do
  [ -e "$z/$attr" ] || fail "Missing ZRAM writeback interface $attr"
done
[ "$(cat "$z/initstate")" = 0 ] || fail "ZRAM already initialized; configure before Android enables swap"
[ "$(cat "$z/backing_dev")" = none ] || fail "ZRAM already has backing storage"
# Conservative per-session 400 MiB write budget (102400 4 KiB units).
# This is separate from backing capacity and is not an automatic daily reset.
printf '%s\n' 1 > "$z/writeback_limit_enable"
printf '%s\n' 102400 > "$z/writeback_limit"
printf '%s\n' "$backing" > "$z/backing_dev"
[ "$(cat "$z/backing_dev")" != none ] || fail "Backing attachment not confirmed"
echo "3 GiB backing attached; 400 MiB writeback budget. Continue normal ZRAM initialization."
