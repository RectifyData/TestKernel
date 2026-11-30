#!/usr/bin/env python3
"""Integration test using synthetic AArch64 objects; requires clang and LLVM objdump."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

scanner = Path(__file__).with_name('check-linker-isa.py')
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    def assemble(name, instructions, arch):
        src = tmp / (name + '.s')
        obj = tmp / (name + '.o')
        src.write_text('.text\n.global _start\n_start:\n' + instructions + '\n')
        subprocess.run(['clang', '--target=aarch64-linux-gnu', '-march=' + arch,
                        '-c', str(src), '-o', str(obj)], check=True)
        return obj
    def scan(path):
        return subprocess.run([sys.executable, str(scanner), str(path)],
                              text=True, capture_output=True)
    base = scan(assemble('base', 'nop\nadd x0,x0,x1\nret', 'armv8-a'))
    assert base.returncode == 0, base.stderr
    assert not json.loads(base.stdout)['findings']
    mixed = scan(assemble('mixed', 'nop\ncpyfp [x0]!, [x1]!, x2!\nptrue p0.b\nsqrdmlah z0.h,z1.h,z2.h\nsmstart\nfmopa za0.s,p0/m,p1/m,z0.s,z1.s\nret',
                          'armv9.3-a+sme+sve2+mops'))
    assert mixed.returncode == 1, mixed.stderr
    report = json.loads(mixed.stdout)
    assert all(report['counts'][key] > 0 for key in ('MOPS','SVE','SVE2','SME')), report
    assert len(report['findings']) == 5, report
    bad = tmp / 'not-elf'
    bad.write_text('invalid')
    assert scan(bad).returncode == 2
    assert scan(tmp / 'missing').returncode == 2
print('PASS: baseline, four extension families, malformed and missing ELF')
