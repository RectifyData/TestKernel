#!/usr/bin/env python3
"""Host-side regression tests for make-boot-image.py."""

import gzip
import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("make-boot-image.py")
SPEC = importlib.util.spec_from_file_location("make_boot_image", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("cannot load make-boot-image.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class BootImageTests(unittest.TestCase):
    def test_creates_full_size_boot_image_and_validates_every_section(self):
        kernel = gzip.compress(b"synthetic A20s kernel\n" * 1024, mtime=0) + b"\x00DTB\x00synthetic"
        image = MODULE.build_boot_image(kernel)
        info = MODULE.verify_boot_image(image, kernel)
        self.assertEqual(len(image), 64 * 1024 * 1024)
        self.assertEqual(info["format"], "Android boot image v1")
        self.assertEqual(info["partition"], "boot")
        self.assertEqual(info["ramdisk_size_bytes"], 0)
        self.assertEqual(info["board"], "SRPSF13B002")

    def test_rejects_non_gzip_payload(self):
        with self.assertRaisesRegex(ValueError, "not gzip-based"):
            MODULE.build_boot_image(b"not-a-kernel")

    def test_rejects_empty_payload(self):
        with self.assertRaisesRegex(ValueError, "empty"):
            MODULE.build_boot_image(b"")

    def test_rejects_corrupted_embedded_payload(self):
        kernel = gzip.compress(b"kernel", mtime=0)
        image = bytearray(MODULE.build_boot_image(kernel))
        image[MODULE.PAGE_SIZE + 2] ^= 0xFF
        with self.assertRaisesRegex(ValueError, "does not match"):
            MODULE.verify_boot_image(bytes(image), kernel)

    def test_rejects_corrupted_samsung_footer(self):
        kernel = gzip.compress(b"kernel", mtime=0)
        image = bytearray(MODULE.build_boot_image(kernel))
        image[-MODULE.AVB_FOOTER_SIZE] = 0
        with self.assertRaisesRegex(ValueError, "missing AVBf"):
            MODULE.verify_boot_image(bytes(image), kernel)


if __name__ == "__main__":
    unittest.main(verbosity=2)
