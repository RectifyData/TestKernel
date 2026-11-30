#!/usr/bin/env python3
"""Install generic legacy ARM64 emulator sources into a matching source tree."""
import argparse
from pathlib import Path
import re
import shutil

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
a = p.parse_args()
root = a.source.resolve()
bundle = Path(__file__).resolve().parent
kconfig = root / 'arch/arm64/Kconfig'
makefile = root / 'arch/arm64/kernel/Makefile'
for file in (kconfig, makefile, root / 'Makefile', root / 'arch/arm64/include/asm/traps.h',
             root / 'arch/arm64/include/asm/fpsimd.h'):
    if not file.is_file():
        p.error(f'missing matching ARM64 kernel source: {file}')
traps = (root / 'arch/arm64/include/asm/traps.h').read_text()
fpsimd = (root / 'arch/arm64/include/asm/fpsimd.h').read_text()
for token in ('register_undef_hook', 'arm64_notify_segfault'):
    if token not in traps:
        p.error('unsupported trap API: ' + token)
for token in ('fpsimd_preserve_current_state', 'fpsimd_update_current_state', 'vregs'):
    if token not in fpsimd:
        p.error('unsupported FPSIMD API: ' + token)
for file, symbol in [('mops_emu.c', 'ARM64_MOPS_EMULATION'), ('sve_emu.c', 'ARM64_SVE_EMULATION')]:
    shutil.copyfile(bundle / file, root / 'arch/arm64/kernel' / file)
    k = kconfig.read_text()
    if not re.search(r'^config ' + symbol + r'\s*$', k, re.M):
        with kconfig.open('a') as f:
            f.write(f'\nconfig {symbol}\n\tbool "Experimental {symbol} subset"\n\tdefault n\n')
    m = makefile.read_text()
    if not re.search(r'^[^\n#]*CONFIG_' + symbol + r'\)[^\n]*' + re.escape(file[:-2] + '.o'), m, re.M):
        with makefile.open('a') as f:
            f.write(f'\nobj-$(CONFIG_{symbol}) += {file[:-2]}.o\n')
print('Applied emulator source files; the device build must enable both CONFIG symbols.')
