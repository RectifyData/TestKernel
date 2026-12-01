# A20s ZRAM writeback

The A20s kernel already contains the upstream-style ZRAM writeback driver.
The stock defconfig had disabled it. Both the A20s defconfig and GSI
fragment now enable it with a 3072 MiB (3 GiB) maximum addressable backing
capacity per ZRAM device. One page is reserved internally; effective capacity
is slightly less. The ordinary compressed ZRAM swap size is unchanged.

No storage partition is automatically created, resized, formatted or
selected. Writeback requires an explicitly provisioned, unused block
partition. The supplied opt-in helper is deliberately limited to a dedicated
partition named zram_writeback with exactly 3072 MiB capacity. Do not rename
a data-bearing partition to satisfy the helper. Back up data first. This
helper must run before zram0 is initialized by Android; it refuses active
ZRAM and does not reset it or disable swap. It is not an init service.

Run as root only after verifying the dedicated partition is disposable:
    sh zram-writeback.sh --attach /dev/block/by-name/zram_writeback

The helper enables a conservative 400 MiB cumulative session writeback
budget (102400 4 KiB units) to limit eMMC wear. It does not schedule
writeback or change Android's normal swap initialization. Android or an
administrator must trigger idle/huge writeback via the supported sysfs
interface. No daily replenishment is automatic. Check backing_dev,
bd_stat, and writeback_limit under /sys/block/zram0. Physical storage and
Android SELinux policy have not been verified. Do not flash solely based
on compile results. No changes to the generic translator branch.
