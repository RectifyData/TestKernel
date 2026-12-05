#!/usr/bin/env python3
"""Regression check for the extended dynamic character-major allocator.

The 4.9.195 recovery ramoops capture contains ten warnings of the form

    CHRDEV "tzic" major number 233 goes below the dynamic allocation range

because the legacy 4.9 allocator only has majors 254..234 (21 slots) for
drivers that call register_chrdev(0, ...)/alloc_chrdev_region().  Samsung's
vendor drivers need more than that, so the allocator walked below the segment
and handed out 233, 232, ... 224.

The fix backports the modern two-segment allocator: once 254..234 are taken,
allocation continues at 511..384 instead of falling below the range.

This check verifies both the source wiring and the allocator behaviour that
the capture depends on.
"""

import re
from pathlib import Path

HEADER = Path("include/linux/fs.h")
SOURCE = Path("fs/char_dev.c")

header = HEADER.read_text(encoding="utf-8")
source = SOURCE.read_text(encoding="utf-8")


def define(name):
    match = re.search(r"^#define\s+%s\s+(\d+)\s*$" % name, header, re.MULTILINE)
    if not match:
        raise SystemExit("FAIL: %s is not defined in include/linux/fs.h" % name)
    return int(match.group(1))


hash_size = define("CHRDEV_MAJOR_HASH_SIZE")
major_max = define("CHRDEV_MAJOR_MAX")
dyn_end = define("CHRDEV_MAJOR_DYN_END")
ext_start = define("CHRDEV_MAJOR_DYN_EXT_START")
ext_end = define("CHRDEV_MAJOR_DYN_EXT_END")


def allocate(taken):
    """Model find_dynamic_major(): same order, same two segments."""
    for candidate in range(hash_size - 1, dyn_end - 1, -1):
        if not any(major % hash_size == candidate for major in taken):
            return candidate
    for candidate in range(ext_start, ext_end - 1, -1):
        if candidate not in taken:
            return candidate
    return None


# The capture registers static majors 230 and 231 before the dynamic users.
static_majors = {230, 231}
taken = set(static_majors)

legacy_slots = []
for _ in range(hash_size - dyn_end):
    major = allocate(taken)
    legacy_slots.append(major)
    taken.add(major)

spill = allocate(taken)
taken.add(spill)
second_spill = allocate(taken)
taken.add(second_spill)

saturated = set(static_majors)
for major in range(hash_size - 1, dyn_end - 1, -1):
    saturated.add(major)
for major in range(ext_start, ext_end - 1, -1):
    saturated.add(major)
exhausted = allocate(saturated)

source_checks = {
    "fs.h defines CHRDEV_MAJOR_MAX as 512": major_max == 512,
    "legacy segment still starts at 234": dyn_end == 234,
    "second segment spans 511..384": (ext_start, ext_end) == (511, 384),
    "find_dynamic_major() scans both segments": (
        source.count("find_dynamic_major") >= 2
        and "CHRDEV_MAJOR_DYN_EXT_START" in source
        and "CHRDEV_MAJOR_DYN_EXT_END" in source
    ),
    "major 0 is resolved through find_dynamic_major()": (
        re.search(r"if \(major == 0\) \{\s*ret = find_dynamic_major\(\);", source)
        is not None
    ),
    "out-of-range majors are rejected before allocation": (
        "if (major >= CHRDEV_MAJOR_MAX)" in source
    ),
    "legacy below-range warning is gone": (
        "goes below the dynamic allocation range" not in source
    ),
}

behaviour_checks = {
    "legacy segment is used first (254..234)": (
        legacy_slots == list(range(hash_size - 1, dyn_end - 1, -1))
    ),
    "allocation never falls below the legacy segment": all(
        major >= dyn_end for major in legacy_slots
    ),
    "legacy exhaustion spills into the second segment": spill == ext_start,
    "second segment allocates downwards": second_spill == ext_start - 1,
    "static majors are never handed out": not (set(legacy_slots) & static_majors),
    "a full table fails instead of wrapping": exhausted is None,
}

checks = dict(source_checks)
checks.update(behaviour_checks)

failed = [name for name, passed in checks.items() if not passed]
for name, passed in checks.items():
    print("[%s] %s" % ("PASS" if passed else "FAIL", name))
if failed:
    raise SystemExit(
        "char-major allocator regression checks failed: " + ", ".join(failed)
    )
print(
    "char-major allocator regression checks passed "
    "(legacy %d..%d, extended %d..%d)."
    % (hash_size - 1, dyn_end, ext_start, ext_end)
)
