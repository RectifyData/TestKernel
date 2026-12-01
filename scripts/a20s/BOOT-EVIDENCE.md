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
Do not flash device-tree.tar.gz. Existing AnyKernel3 package replaces
only Image.gz and preserves the other components; it does not install
these source or compiled device tree artifacts.
