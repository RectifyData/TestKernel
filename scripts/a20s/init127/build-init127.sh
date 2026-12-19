#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$1"
mkdir -p "$OUT"

clang --target=aarch64-linux-gnu -fuse-ld=lld \
  -O2 -Wall -Wextra -Werror \
  -ffreestanding -fno-builtin -fno-stack-protector \
  -fno-pic -fno-pie -nostdlib -static \
  -Wl,-e,_start -Wl,--build-id=none -Wl,-z,max-page-size=4096 \
  "$HERE/bootstrap.c" -o "$OUT/init"

python3 "$HERE/package_fix.py" --binary "$OUT/init" --out-dir "$OUT"
python3 "$HERE/test_fix.py" "$OUT/init"
(
  cd "$OUT"
  sha256sum init A20s-Init127-System-Init-Fix.zip \
    A20s-Init127-System-Init-Restore.zip > SHA256SUMS
)
echo "Build output: $OUT"
