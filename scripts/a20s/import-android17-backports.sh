#!/usr/bin/env bash
# Import the generic delta of a pinned Android 17-compatible Qualcomm 4.9 donor.
# Never force-push or modify main. Preserve conflicts for explicit review.
set -euo pipefail
base=a30605a54f3b92627d868f169c72ef9c6ef82123
tip=4d88c14d44e2fce7fb1659721ef346f6344e453a
a20s=$(git rev-parse HEAD)
report=$(realpath "${1:?report directory required}")
mkdir -p "$report"
test -z "$(git status --porcelain --untracked-files=no)"
git config user.name "A20s Backport CI"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git remote add a17donor https://github.com/anton-scholten/android_kernel_samsung_sdm670.git
git config remote.a17donor.promisor true
git config remote.a17donor.partialclonefilter blob:none
git fetch --no-tags --filter=blob:none a17donor "$base" "$tip"
git merge-base --is-ancestor "$base" "$tip"
git log --reverse --format='%H %an <%ae> %s' "$base..$tip" > "$report/donor-commits.txt"
printf 'A20s %s\nDonor base %s\nDonor tip %s\n' "$a20s" "$base" "$tip" > "$report/pins.txt"
git diff --name-only "$base" "$tip" > "$report/all-donor-paths.txt"
# Keep device-specific DT, drivers, firmware, defconfig, boot packaging intact.
scope=(arch/arm64 include kernel mm fs net security lib block crypto ipc init virt
       drivers/android drivers/dma-buf drivers/staging/android drivers/net
       ':(exclude)arch/arm64/boot/dts' ':(exclude)arch/arm64/configs'
       ':(exclude)arch/arm64/boot/Makefile' ':(exclude)arch/arm64/Makefile'
       ':(exclude)drivers/net/ethernet/qualcomm' ':(exclude)drivers/net/wireless'
       ':(exclude)drivers/net/ethernet/samsung' ':(exclude)drivers/net/usb'
       ':(exclude)drivers/net/ethernet/stmicro')
git diff --name-only "$base" "$tip" -- "${scope[@]}" > "$report/selected-paths.txt"
comm -23 <(LC_ALL=C sort -u "$report/all-donor-paths.txt") <(LC_ALL=C sort -u "$report/selected-paths.txt") > "$report/excluded-paths-review.txt"
git diff --binary --full-index "$base" "$tip" -- "${scope[@]}" > "$report/donor-generic.patch"
# Create two virtual commits with the same donor base. Git ort performs an
# actual three-way merge of generic donor changes against the A20s source.
index=$(mktemp)
rm -f "$index"
trap 'rm -f "$index" "$index.lock"' EXIT
GIT_INDEX_FILE="$index" git read-tree "$base"
GIT_INDEX_FILE="$index" git apply --cached "$report/donor-generic.patch"
donor_tree=$(GIT_INDEX_FILE="$index" git write-tree)
donor_virtual=$(printf 'Scoped donor delta %s..%s\n' "$base" "$tip" | git commit-tree "$donor_tree" -p "$base")
target_virtual=$(printf 'Virtual A20s merge target %s\n' "$a20s" | git commit-tree "$(git rev-parse "$a20s^{tree}")" -p "$base")
git switch --detach "$target_virtual"
set +e
git -c merge.renames=true merge --no-commit --no-ff "$donor_virtual" > "$report/merge.log" 2>&1
rc=$?
set -e
git diff --name-only --diff-filter=U -z > "$report/conflicts.z"
tr '\0' '\n' < "$report/conflicts.z" > "$report/conflicts.txt"
if (( rc != 0 )); then
    test -s "$report/conflicts.z" || { cat "$report/merge.log"; exit "$rc"; }
    git diff --cc > "$report/conflict-diff.patch"
    git ls-files -u > "$report/conflict-index.txt"
    # Save only cleanly merged changes on a review branch. Conflict paths stay
    # exactly as in the original A20s tree; never silently choose donor code.
    git restore --source="$a20s" --staged --worktree --pathspec-from-file="$report/conflicts.z" --pathspec-file-nul
    status=NEEDS_CONFLICT_REVIEW
else
    status=MERGED_GENERIC_DELTA
fi
test -z "$(git ls-files -u)"
tree=$(git write-tree)
git merge --quit
integration=$(printf 'Stage Android 17 donor generic backports (%s)\n\nDonor base: %s\nDonor tip: %s\nA20s base: %s\nThis is an experimental review tree, not a certified bootable kernel.\n' "$status" "$base" "$tip" "$a20s" | git commit-tree "$tree" -p "$a20s")
git switch --detach "$integration"
printf '%s\n' "$integration" > "$report/integration-sha.txt"
printf '%s\n' "$status" > "$report/status.txt"
git diff --stat "$a20s" "$integration" > "$report/integration-stat.txt"
echo "$status: $integration"
