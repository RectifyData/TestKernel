#!/usr/bin/env python3
"""Report newer ISA instructions in an AArch64 ELF; not a boot certificate."""
import argparse
import collections
import json
import re
import subprocess
import sys
from pathlib import Path

FEATURES = {'MOPS': '+mops', 'SVE': '+sve', 'SVE2': '+sve2', 'SME': '+sme'}
LINE = re.compile(r'^\s*([0-9a-fA-F]+):\s+(?:[0-9a-fA-F]{8}|(?:[0-9a-fA-F]{2}\s+){3}[0-9a-fA-F]{2})\s+(.+?)\s*$')


def decode(tool, path, feature=None):
    args = [tool, '-d', '--mcpu=cortex-a53']
    if feature:
        args.append('--mattr=' + feature)
    proc = subprocess.run(args + [str(path)], text=True, capture_output=True, check=True)
    if proc.stderr.strip():
        raise ValueError(proc.stderr.strip())
    section = None
    result = {}
    for line in proc.stdout.splitlines():
        if line.startswith('Disassembly of section '):
            section = line.removeprefix('Disassembly of section ').rstrip(':')
        match = LINE.match(line)
        if section is not None and match:
            result[(section, int(match[1], 16))] = match[2]
    if not result:
        raise ValueError('No executable-section instructions decoded')
    return result


def scan(tool, path):
    with path.open('rb') as file:
        hdr = file.read(20)
    if len(hdr) < 20 or hdr[:6] != b'\x7fELF\x02\x01' or hdr[18:20] != b'\xb7\x00':
        raise ValueError('Expected little-endian ELF64 AArch64')
    base = decode(tool, path)
    extended = {name: decode(tool, path, flag) for name, flag in FEATURES.items()}
    if any(view.keys() != base.keys() for view in extended.values()):
        raise ValueError('Disassembly address sets differ; cannot compare reliably')
    findings = []
    counts = collections.Counter()
    unknown = 0
    for key, instruction in base.items():
        mnemonic = instruction.split()[0].lower()
        if mnemonic in ('smstart', 'smstop'):
            # HINT aliases may be harmless on older CPUs; still flag for review.
            names = ['SME']
            kind = 'streaming-mode-hint'
        elif mnemonic == '<unknown>':
            names = [name for name, view in extended.items() if not view[key].startswith('<unknown>')]
            if 'SVE' in names and 'SVE2' in names:
                names.remove('SVE2')
            kind = 'extension-instruction'
            if not names:
                unknown += 1
                continue
        else:
            continue
        counts.update(names)
        findings.append({'section': key[0], 'address': hex(key[1]), 'features': names,
                         'kind': kind, 'instruction': next((extended[n][key] for n in names if not extended[n][key].startswith('<unknown>')), instruction)})
    return {'file': str(path), 'cpu': 'cortex-a53', 'counts': {n: counts[n] for n in FEATURES},
            'unclassified_unknown': unknown, 'findings': findings,
            'note': 'Static candidates only; guarded code and data may appear. No finding does not prove compatibility. Never spoof HWCAP.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('elf', type=Path, help='Extracted bootstrap/linker64 or another AArch64 ELF')
    parser.add_argument('--objdump', default='llvm-objdump', help='Modern LLVM objdump executable')
    args = parser.parse_args()
    try:
        result = scan(args.objdump, args.elf)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print('ISA scan failed: ' + str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 1 if result['findings'] or result['unclassified_unknown'] else 0


if __name__ == '__main__':
    sys.exit(main())
