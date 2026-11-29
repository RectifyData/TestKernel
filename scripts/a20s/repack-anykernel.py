#!/usr/bin/env python3
"""Update the previously published A20s AnyKernel3 installer without changing its flash logic."""
from copy import copy
import hashlib
import sys
import zipfile
from pathlib import Path

OLD_ZIP = "44ee554682ca7784aebfcfbce54690a216089b2407bd90d0fb5eb4bb81a45b88"
MEMBER = "Image.gz"
OLD_PAYLOAD = "f1d0111fd279ffdfeb56fc3f8e7cf29f5881b43f28ddd09ce9b44af4ed22e5b6"
def digest(data):
    return hashlib.sha256(data).hexdigest()

def main():
    template, artifacts = map(Path, sys.argv[1:])
    if digest(template.read_bytes()) != OLD_ZIP:
        raise RuntimeError("Unexpected template checksum")
    out = artifacts / "A20s-KSU-3.4.0-AnyKernel3.zip"
    with zipfile.ZipFile(template) as old:
        entries = old.infolist()
        names = [x.filename for x in entries]
        if len(set(names)) != len(names) or old.testzip() is not None:
            raise RuntimeError("Invalid template ZIP")
        if MEMBER not in names or digest(old.read(MEMBER)) != OLD_PAYLOAD:
            raise RuntimeError("Unexpected original Image.gz payload")
        name = payload = MEMBER
        new_payload = (artifacts / payload).read_bytes()
        if not new_payload:
            raise RuntimeError("Empty replacement payload")
        with zipfile.ZipFile(out, "x") as new:
            new.comment = old.comment
            for x in entries:
                new.writestr(copy(x), new_payload if x.filename == name else old.read(x))
        with zipfile.ZipFile(out) as new:
            if new.testzip() is not None or new.namelist() != names:
                raise RuntimeError("ZIP integrity or member list failure")
            for x in entries:
                expected = new_payload if x.filename == name else old.read(x)
                if new.read(x.filename) != expected:
                    raise RuntimeError("Unexpected member change: " + x.filename)
                if new.getinfo(x.filename).external_attr != x.external_attr:
                    raise RuntimeError("Unexpected member mode change: " + x.filename)
        print("Updated only verified kernel payload:", name, "from", payload)
        print("AnyKernel3 SHA-256:", digest(out.read_bytes()))

if __name__ == "__main__":
    main()
