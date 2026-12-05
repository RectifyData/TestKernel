#!/usr/bin/env python3
"""Create and verify a standalone Samsung Galaxy A20s Android boot image.

The A20s uses an A-only system-as-root layout: normal boot.img contains the
kernel payload, while recovery.img has a separate recovery ramdisk. The kernel
build's Image.gz-dtb is wrapped in an Android boot header v1, not an AnyKernel
installer.

Board parameters are taken from TeamWin/android_device_samsung_a20s:
header v1, 2048-byte pages, base 0x80000000, tags offset 0x01e00000,
board SRPSF13B002, and a 64 MiB boot partition.

The Samsung trailer follows GalaxyA20s/A20s-Fix-Bootable-Image: the
SEANDROIDENFORCE marker, a 512-byte SignerVer02 block, zero padding, and the
64-byte AVBf v1.0 footer. This is a legacy compatibility structure, not a
cryptographic AVB signature.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

PAGE_SIZE = 2048
PARTITION_SIZE = 64 * 1024 * 1024
BOOT_BASE = 0x80000000
KERNEL_OFFSET = 0x00008000
TAGS_OFFSET = 0x01E00000
HEADER_VERSION = 1
HEADER_V1_SIZE = 1648
BOARD_NAME = b"SRPSF13B002"
CMDLINE = (
    "console=ttyMSM0,115200,n8 androidboot.console=ttyMSM0 "
    "androidboot.hardware=qcom msm_rtb.filter=0x237 ehci-hcd.park=3 "
    "lpm_levels.sleep_disabled=1 androidboot.bootdevice=7824900.sdhci "
    "earlycon=msm_serial_dm,0x78af000 "
    "firmware_class.path=/vendor/firmware_mnt/image "
    "androidboot.usbconfigfs=true"
).encode("ascii")

BOOT_MAGIC = b"ANDROID!"
SEANDROID_ENFORCE = b"SEANDROIDENFORCE"
SIGNERVER2_MAGIC = b"SignerVer02"
SIGNERVER2_BLOCK_SIZE = 512
AVB_FOOTER_MAGIC = b"AVBf"
AVB_FOOTER_SIZE = 64
AVB_FOOTER_MAJOR = 1
AVB_FOOTER_MINOR = 0


def align(value: int, boundary: int) -> int:
    return (value + boundary - 1) // boundary * boundary


def boot_id(kernel: bytes) -> bytes:
    """Compute the Android boot image v0/v1 SHA-1 ID field."""
    digest = hashlib.sha1()
    for payload in (kernel, b"", b"", b""):
        digest.update(payload)
        digest.update(struct.pack("<I", len(payload)))
    return digest.digest().ljust(32, b"\x00")


def make_header(kernel: bytes) -> bytes:
    if len(CMDLINE) >= 512:
        raise ValueError("A20s command line exceeds the v1 header field")
    header = struct.pack(
        "<8s10I16s512s32s1024sIQI",
        BOOT_MAGIC,
        len(kernel),
        BOOT_BASE + KERNEL_OFFSET,
        0, 0, 0, 0,  # Empty ramdisk and second stage
        BOOT_BASE + TAGS_OFFSET,
        PAGE_SIZE,
        HEADER_VERSION,
        0,  # os_version
        BOARD_NAME.ljust(16, b"\x00"),
        CMDLINE.ljust(512, b"\x00"),
        boot_id(kernel),
        bytes(1024),
        0,  # recovery_dtbo_size
        0,  # recovery_dtbo_offset
        HEADER_V1_SIZE,
    )
    if len(header) != HEADER_V1_SIZE:
        raise AssertionError(f"unexpected v1 header size: {len(header)}")
    return header


def build_boot_image(kernel: bytes) -> bytes:
    """Wrap Image.gz-dtb and add the A20s bootloader compatibility trailer."""
    if not kernel:
        raise ValueError("kernel payload is empty")
    if not kernel.startswith(b"\x1f\x8b"):
        raise ValueError("kernel payload is not gzip-based Image.gz-dtb")

    image = make_header(kernel)
    image += bytes(PAGE_SIZE - len(image))
    image += kernel
    image += bytes(align(len(image), PAGE_SIZE) - len(image))

    image += SEANDROID_ENFORCE
    image += SIGNERVER2_MAGIC.ljust(SIGNERVER2_BLOCK_SIZE, b"\x00")
    original_image_size = len(image)
    if original_image_size + AVB_FOOTER_SIZE > PARTITION_SIZE:
        raise ValueError(
            f"boot image payload is too large ({original_image_size} bytes); "
            f"maximum is {PARTITION_SIZE - AVB_FOOTER_SIZE} bytes"
        )

    image += bytes(PARTITION_SIZE - AVB_FOOTER_SIZE - len(image))
    footer = (
        AVB_FOOTER_MAGIC
        + struct.pack(">IIQ", AVB_FOOTER_MAJOR, AVB_FOOTER_MINOR,
                      original_image_size)
    ).ljust(AVB_FOOTER_SIZE, b"\x00")
    image += footer
    verify_boot_image(image, kernel)
    return image


def verify_boot_image(image: bytes, kernel: bytes) -> dict[str, object]:
    """Strictly validate the header, payload, Samsung trailer, and partition."""
    if len(image) != PARTITION_SIZE:
        raise ValueError(
            f"image must be exactly {PARTITION_SIZE} bytes, got {len(image)}"
        )
    if image[:8] != BOOT_MAGIC:
        raise ValueError("missing ANDROID! boot image magic")

    fields = struct.unpack_from("<8s10I", image, 0)
    (_, kernel_size, kernel_addr, ramdisk_size, ramdisk_addr,
     second_size, second_addr, tags_addr, page_size, header_version,
     _os_version) = fields
    board = image[48:64].split(b"\x00", 1)[0]
    cmdline = image[64:576].split(b"\x00", 1)[0]
    image_id = image[576:608]
    recovery_dtbo_size, recovery_dtbo_offset, header_size = struct.unpack_from(
        "<IQI", image, 1632
    )

    actual = {
        "kernel_size": kernel_size,
        "kernel_addr": kernel_addr,
        "ramdisk_size": ramdisk_size,
        "ramdisk_addr": ramdisk_addr,
        "second_size": second_size,
        "second_addr": second_addr,
        "tags_addr": tags_addr,
        "page_size": page_size,
        "header_version": header_version,
        "board": board,
        "cmdline": cmdline,
        "header_size": header_size,
        "recovery_dtbo_size": recovery_dtbo_size,
        "recovery_dtbo_offset": recovery_dtbo_offset,
    }
    expected = {
        "kernel_size": len(kernel),
        "kernel_addr": BOOT_BASE + KERNEL_OFFSET,
        "ramdisk_size": 0,
        "ramdisk_addr": 0,
        "second_size": 0,
        "second_addr": 0,
        "tags_addr": BOOT_BASE + TAGS_OFFSET,
        "page_size": PAGE_SIZE,
        "header_version": HEADER_VERSION,
        "board": BOARD_NAME,
        "cmdline": CMDLINE,
        "header_size": HEADER_V1_SIZE,
        "recovery_dtbo_size": 0,
        "recovery_dtbo_offset": 0,
    }
    for key, expected_value in expected.items():
        if actual[key] != expected_value:
            raise ValueError(
                f"invalid boot header {key}: {actual[key]!r} != "
                f"{expected_value!r}"
            )
    if image[PAGE_SIZE:PAGE_SIZE + kernel_size] != kernel:
        raise ValueError("embedded kernel does not match Image.gz-dtb")
    if image_id != boot_id(kernel):
        raise ValueError("Android boot image SHA-1 ID does not match payload")

    marker_offset = align(PAGE_SIZE + kernel_size, PAGE_SIZE)
    if image[marker_offset:marker_offset + len(SEANDROID_ENFORCE)] != SEANDROID_ENFORCE:
        raise ValueError("missing Samsung SEANDROIDENFORCE marker")
    signer_offset = marker_offset + len(SEANDROID_ENFORCE)
    signer_block = image[signer_offset:signer_offset + SIGNERVER2_BLOCK_SIZE]
    if (
        len(signer_block) != SIGNERVER2_BLOCK_SIZE
        or not signer_block.startswith(SIGNERVER2_MAGIC)
        or signer_block[len(SIGNERVER2_MAGIC):] != bytes(
            SIGNERVER2_BLOCK_SIZE - len(SIGNERVER2_MAGIC)
        )
    ):
        raise ValueError("invalid Samsung SignerVer02 block")

    original_size = signer_offset + SIGNERVER2_BLOCK_SIZE
    footer = image[-AVB_FOOTER_SIZE:]
    if footer[:4] != AVB_FOOTER_MAGIC:
        raise ValueError("missing AVBf footer")
    major, minor, footer_original_size = struct.unpack(">IIQ", footer[4:20])
    if (major, minor) != (AVB_FOOTER_MAJOR, AVB_FOOTER_MINOR):
        raise ValueError(f"unsupported AVB footer version {major}.{minor}")
    if footer_original_size != original_size:
        raise ValueError("AVB footer original image size is inconsistent")
    if footer[20:] != bytes(AVB_FOOTER_SIZE - 20):
        raise ValueError("AVB footer reserved bytes are not zero")
    if image[original_size:-AVB_FOOTER_SIZE] != bytes(
        PARTITION_SIZE - original_size - AVB_FOOTER_SIZE
    ):
        raise ValueError("partition padding is not zero-filled")

    return {
        "format": "Android boot image v1",
        "partition": "boot",
        "device": "Samsung Galaxy A20s (SM-A207M profile)",
        "board": BOARD_NAME.decode("ascii"),
        "page_size": PAGE_SIZE,
        "partition_size_bytes": PARTITION_SIZE,
        "kernel_size_bytes": kernel_size,
        "kernel_address": hex(kernel_addr),
        "tags_address": hex(tags_addr),
        "ramdisk_size_bytes": 0,
        "kernel_payload": "Image.gz-dtb (gzip kernel with appended DTB)",
        "samsung_seandroidenforce_marker": True,
        "signerver02_block_bytes": SIGNERVER2_BLOCK_SIZE,
        "avb_footer": "AVBf v1.0 compatibility footer (not a cryptographic signature)",
        "device_boot_verified": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kernel", type=Path, help="built Image.gz-dtb")
    parser.add_argument("output", type=Path, help="output standalone boot.img")
    parser.add_argument("--info", type=Path, help="optional JSON build report")
    args = parser.parse_args()

    if not args.kernel.is_file():
        parser.error(f"kernel file does not exist: {args.kernel}")
    if args.output.exists():
        parser.error(f"refusing to overwrite existing image: {args.output}")
    if args.info and args.info.exists():
        parser.error(f"refusing to overwrite existing info file: {args.info}")

    try:
        kernel = args.kernel.read_bytes()
        image = build_boot_image(kernel)
        info = verify_boot_image(image, kernel)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("xb") as output:
            output.write(image)
        if args.info:
            args.info.parent.mkdir(parents=True, exist_ok=True)
            args.info.write_text(json.dumps(info, indent=2) + "\n",
                                 encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(f"boot image build failed: {exc}", file=sys.stderr)
        return 1

    print(f"Created standalone A20s boot image: {args.output}")
    print(f"Size: {len(image)} bytes; Android boot header v1; {PAGE_SIZE}-byte pages")
    print("Verified Samsung SignerVer02 block and A20s AVBf compatibility footer")
    print("Hardware boot is not verified; keep a known-good original boot image.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
