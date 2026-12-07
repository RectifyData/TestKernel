#!/usr/bin/env python3
"""Regression check for A20s skip_initramfs /dev/console bootstrap."""

from pathlib import Path


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"FAIL: {message}")
    print(f"[PASS] {message}")


noinitramfs = Path("init/noinitramfs.c").read_text(encoding="utf-8")
initramfs = Path("init/initramfs.c").read_text(encoding="utf-8")
mounts = Path("init/do_mounts.c").read_text(encoding="utf-8")
defconfig = Path("arch/arm64/configs/a20s_eur_open_defconfig").read_text(
    encoding="utf-8"
)
gsi_config = Path("arch/arm64/configs/a20s_gsi.config").read_text(
    encoding="utf-8"
)
overlay = Path(
    "arch/arm64/boot/dts/qcom/sdm450-pmi632-mtp-s3-S86117AA1.dts"
).read_text(encoding="utf-8")
base_dts = Path("arch/arm64/boot/dts/qcom/sdm450-pmi632.dts").read_text(
    encoding="utf-8"
)

require(
    'if (do_skip_initramfs)' in initramfs
    and 'return default_rootfs();' in initramfs,
    "skip_initramfs uses the kernel's minimal rootfs fallback",
)
require(
    '#include <linux/errno.h>' in noinitramfs
    and noinitramfs.count('err != -EEXIST') >= 3,
    "an existing /dev or /root directory does not abort fallback rootfs setup",
)
require(
    'new_encode_dev(MKDEV(5, 1))' in noinitramfs,
    "fallback rootfs creates the Linux console character device",
)

mkdir_pos = mounts.find('sys_mkdir("dev", 0755)')
mount_pos = mounts.find('devtmpfs_mount("dev")')
console_pos = mounts.find('sys_mknod("dev/console"')
chroot_pos = mounts.find('sys_chroot(".")', console_pos)
require(
    mkdir_pos >= 0 and mount_pos > mkdir_pos and console_pos > mount_pos
    and chroot_pos > console_pos,
    "mounted root gets /dev, devtmpfs, and /dev/console before chroot",
)
require(
    'new_encode_dev(MKDEV(5, 1))' in mounts,
    "mounted root console uses character device major 5, minor 1",
)

uart_fragment_start = overlay.find("fragment@1 {")
uart_fragment_end = overlay.find("fragment@2 {", uart_fragment_start)
uart_fragment = overlay[uart_fragment_start:uart_fragment_end]
require(
    'blsp1_uart0 = "/soc/serial@78af000";' in base_dts
    and 'blsp1_uart0 = "/fragment@1:target:0";' in overlay
    and 'status = "ok";' in uart_fragment,
    "active board overlay enables the UARTDM0 node used by bootargs",
)

for label, config in (("base defconfig", defconfig), ("GSI profile", gsi_config)):
    require("CONFIG_DEVTMPFS=y" in config, f"{label} enables DEVTMPFS")
    require("CONFIG_DEVTMPFS_MOUNT=y" in config, f"{label} mounts devtmpfs at /dev")
    require("CONFIG_SERIAL_MSM=y" in config, f"{label} builds the MSM UART driver")
    require(
        "CONFIG_SERIAL_MSM_CONSOLE=y" in config,
        f"{label} registers ttyMSM console support",
    )

print("skip_initramfs console-bootstrap regression checks passed.")
