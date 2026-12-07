# Boot evidence and packaging
Use bash collect-boot-evidence.sh on a host with ADB after a failed system
boot, immediately upon entering recovery. It is read-only, does not flash
or modify the partition table, and reports unreadable items. The live
kernel version can be recovery. Check the saved pstore banner separately.
The original recovery log had a 4.9.195 banner, not the 4.9.227 build.

Compare effective DTB/DTBO from the actual boot image and recovery before
changing reserved memory. The source base DT uses 0x92100000/1 MiB,
512 KiB records, 256 KiB console and ECC=4; the overlay requests
256 KiB records/console/ftrace/pmsg and does not explicitly set ECC.
Both source files and any built DTB/DTBO are included in device-tree.tar.gz.
The effective recovery layout is not established by the log alone.
Do not flash device-tree.tar.gz.

## Standalone normal-boot image

The kernel workflow publishes A20s-KSU-3.4.0-boot.img as a standalone,
64 MiB Android boot image for the normal boot partition. It wraps
Image.gz-dtb (the compressed kernel with the appended DTB) in Android boot
header v1 using the A20s board parameters: 2048-byte pages, base
0x80000000, kernel offset 0x8000, tags offset 0x01e00000, and board
SRPSF13B002. The image includes the Samsung SEANDROIDENFORCE marker and the
512-byte SignerVer02 / 64-byte AVBf v1.0 compatibility trailer used by the
A20s bootloader.

A20s uses a system-as-root normal-boot layout, so this boot.img deliberately
has no ramdisk. It is not a recovery.img and must not be flashed to the
recovery partition; the recovery image needs its own recovery ramdisk.
CI validates the Android header, embedded kernel, image ID, page layout,
Samsung markers, footer, and exact partition size. Hardware boot remains
unverified. Keep a known-good original boot image and verify the exact model
and bootloader state before flashing.
