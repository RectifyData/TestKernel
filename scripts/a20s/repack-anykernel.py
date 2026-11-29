#!/usr/bin/env python3
"""Update the previously published A20s AnyKernel3 installer without changing its flash logic."""
import hashlib
import sys
import zipfile
from pathlib import Path

OLD_ZIP = "44ee554682ca7784aebfcfbce54690a216089b2407bd90d0fb5eb4bb81a45b88"
PAYLOADS = {
    "b632c6822210c5df8b68a543275fdc2aeff2862d0e5d969e1005814f2b8aa258": "Image",
    "625b29aa59d1808d2ad2997380d3e4bea27e85849bf764d9cf9d47e37c480a1f": "Image.gz",
    "c38e97d8ff15409155bb6c3e50590393e39e14558e1efaa71c8943bdabe3da9b": "Image.gz-dtb",
}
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
        matches = [(x.filename, PAYLOADS[digest(old.read(x))]) for x in entries
                   if not x.is_dir() and digest(old.read(x)) in PAYLOADS]
        if len(matches) != 1:
            raise RuntimeError("Expected exactly one verified prior kernel payload, got " + repr(matches))
        name, payload = matches[0]
        new_payload = (artifacts / payload).read_bytes()
        if not new_payload:
            raise RuntimeError("Empty replacement payload")
        with zipfile.ZipFile(out, "x") as new:
            new.comment = old.comment
            for x in entries:
                new.writestr(x, new_payload if x.filename == name else old.read(x))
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
