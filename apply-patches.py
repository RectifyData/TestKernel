#!/usr/bin/env python3
"""Conservative source integration; validate all inputs before modifying any file."""
import argparse
from pathlib import Path
import re

def apply(root, bundle):
    root = root.resolve()
    kconfig = root/'arch/arm64/Kconfig'
    makefile = root/'arch/arm64/kernel/Makefile'
    traps = root/'arch/arm64/include/asm/traps.h'
    fpsimd = root/'arch/arm64/include/asm/fpsimd.h'
    proc = root/'arch/arm64/include/asm/processor.h'
    uaccess = root/'arch/arm64/include/asm/uaccess.h'
    for file in (kconfig, makefile, root/'Makefile', traps, fpsimd, proc, uaccess):
        if not file.is_file() or file.is_symlink() or not file.resolve().is_relative_to(root):
            raise ValueError(f'Unsupported source layout: {file}')
    checks = [(traps, ('register_undef_hook','arm64_notify_segfault','struct undef_hook','instr_mask','pstate_mask')),
              (fpsimd, ('fpsimd_preserve_current_state','fpsimd_update_current_state','struct fpsimd_state','vregs')),
              (proc, ('struct fpsimd_state','fpsimd_state','USER_DS')),
              (uaccess, ('segment_eq','get_fs','get_user','put_user'))]
    for file, tokens in checks:
        source = file.read_text()
        for token in tokens:
            if token not in source:
                raise ValueError(f'Unsupported kernel API {token} in {file.name}')
    k = kconfig.read_text()
    m = makefile.read_text()
    pending = []
    for file, symbol in [('mops_emu.c','ARM64_MOPS_EMULATION'),('sve_emu.c','ARM64_SVE_EMULATION')]:
        dest = root/'arch/arm64/kernel'/file
        payload = (bundle/file).read_bytes()
        if dest.is_symlink() or not dest.resolve().is_relative_to(root):
            raise ValueError(f'Unexpected symlink: {dest}')
        if dest.exists() and (not dest.is_file() or dest.read_bytes() != payload):
            raise ValueError(f'Existing different emulator source: {dest}; manual review required')
        count = len(re.findall(r'^config '+symbol+r'\s*$',k,re.M))
        refs = re.findall(r'^[^\n#]*CONFIG_'+symbol+r'\)[^\n]*$',m,re.M)
        if count>1 or len(refs)>1 or (refs and file[:-2]+'.o' not in refs[0]):
            raise ValueError(f'Conflicting integration for {symbol}')
        if not count:
            k += f'\nconfig {symbol}\n\tbool "Experimental {symbol} subset"\n\tdefault n\n'
        if not refs:
            m += f'\nobj-$(CONFIG_{symbol}) += {file[:-2]}.o\n'
        pending.append((dest,payload))
    for dest,payload in pending:
        dest.write_bytes(payload)
    kconfig.write_text(k)
    makefile.write_text(m)
    print('Translator sources integrated; runtime remains opt-in.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    a=p.parse_args()
    try: apply(a.source,Path(__file__).resolve().parent)
    except (OSError,ValueError) as exc: p.error(str(exc))
