#!/usr/bin/env bash
# Experimental filesystem donor import. This never modifies main.
set -euo pipefail
donor=401189fdfc65359ded5f1271e89974e22643222b
report="${1:?report dir}"
mkdir -p "$report"
git remote add fscryptdonor https://github.com/ExyHyperBrick/android_kernel_samsung_exynos9810.git
git fetch --no-tags --depth=1 --filter=blob:none fscryptdonor "$donor"
# Import matching filesystem implementations as a coherent source snapshot,
# not just the ioctl switch statements or UAPI headers.
paths=(fs/ext4 fs/f2fs include/linux/f2fs_fs.h include/trace/events/ext4.h include/trace/events/f2fs.h include/linux/fsverity.h include/uapi/linux/fsverity.h include/linux/unicode.h)
for path in "${paths[@]}"; do
  git cat-file -e "$donor:$path"
done
git restore --source="$donor" --staged --worktree -- "${paths[@]}"
git diff --cached --stat > "$report/filesystem-import-stat.txt"
git diff --cached --name-status > "$report/filesystem-import-paths.txt"
for path in fs/ext4/ioctl.c fs/f2fs/file.c; do
  for op in ADD_ENCRYPTION_KEY REMOVE_ENCRYPTION_KEY GET_ENCRYPTION_KEY_STATUS GET_ENCRYPTION_POLICY_EX; do
    grep -q "FS_IOC_$op" "$path" || { echo "Missing $op in $path" >&2; exit 1; }
  done
done
git config user.name "A20s fscrypt review CI"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git commit -m "Stage pinned fscrypt v2 ext4/F2FS integration (software-only, do not flash)" -m "Source: ExyHyperBrick/android_kernel_samsung_exynos9810@$donor"
git rev-parse HEAD > "$report/source-sha.txt"
