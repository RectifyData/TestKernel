#!/bin/bash
set -euo pipefail
root="$(realpath "$1")"
track="$2"
out="$(realpath "$3")"
upstream=https://github.com/KernelSU-Next/KernelSU-Next.git
case "$track" in
  legacy) ref=refs/heads/legacy ;;
  stable)
    tag="$(python3 - <<'PY'
import json, urllib.request, re
req=urllib.request.Request('https://api.github.com/repos/KernelSU-Next/KernelSU-Next/releases/latest',headers={'User-Agent':'boot-patch-workflow'})
with urllib.request.urlopen(req,timeout=30) as r: d=json.load(r)
tag=d['tag_name']
if d['draft'] or d['prerelease'] or not re.fullmatch(r'v\d+\.\d+\.\d+',tag): raise SystemExit('Unexpected stable tag')
print(tag)
PY
)"
    ref="refs/tags/$tag" ;;
  *) exit 2 ;;
esac
# Keep existing source integration only if it uses the canonical symlink.
ksu="$root/KernelSU-Next"
driver="$root/drivers/kernelsu"
if [[ -e "$driver" || -L "$driver" ]]; then
  [[ -L "$driver" && "$(readlink "$driver")" == ../KernelSU-Next/kernel ]] ||
    { echo 'Existing noncanonical KernelSU integration requires a device adapter.' >&2; exit 1; }
fi
if [[ -e "$ksu" || -L "$ksu" ]]; then
  [[ -d "$ksu" && ! -L "$ksu" ]] || exit 1
  # Disposable source checkout only. Refuse a populated tracked vendored tree.
  if ! git -C "$root" ls-files --stage KernelSU-Next | grep -q '^160000 '; then
    echo 'Existing vendored KernelSU tree requires migration.' >&2; exit 1
  fi
  rm -rf -- "$ksu"
fi
git init -q "$ksu"
git -C "$ksu" remote add origin "$upstream"
git -C "$ksu" fetch --no-tags origin "$ref"
git -C "$ksu" checkout --detach FETCH_HEAD
commit="$(git -C "$ksu" rev-parse HEAD)"
test -f "$ksu/kernel/Kconfig"
if [[ ! -L "$driver" ]]; then ln -s ../KernelSU-Next/kernel "$driver"; fi
grep -Fq 'obj-$(CONFIG_KSU) += kernelsu/' "$root/drivers/Makefile" ||
  printf '\nobj-$(CONFIG_KSU) += kernelsu/\n' >> "$root/drivers/Makefile"
grep -Fq 'source "drivers/kernelsu/Kconfig"' "$root/drivers/Kconfig" ||
  printf '\nsource "drivers/kernelsu/Kconfig"\n' >> "$root/drivers/Kconfig"

# The legacy A20s branch uses manual hooks. Generic legacy kernels need
# matching hook integration already present, or a custom device adapter.
python3 - "$out/ksu.json" "$track" "$ref" "$commit" <<'PY'
import json,sys
from pathlib import Path
Path(sys.argv[1]).write_text(json.dumps(dict(track=sys.argv[2],ref=sys.argv[3],commit=sys.argv[4]),indent=2)+'\n')
PY
echo "Resolved KernelSU Next $ref at $commit"
