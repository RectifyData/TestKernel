#!/usr/bin/env python3
"""Check that a rebuilt kernel preserves security and device-critical config."""
import argparse
import json
import re
from pathlib import Path
import importlib.util

def config(path):
    return parse_config(path.read_text())

def parse_config(source):
    out = {}
    for line in source.splitlines():
        if line.startswith('CONFIG_') and '=' in line:
            key,value = line.split('=',1)
        else:
            m = re.fullmatch(r'# (CONFIG_[A-Z0-9_]+) is not set',line)
            if not m: continue
            key,value=m[1],'n'
        if key in out and out[key]!=value:
            raise ValueError(f'Conflicting config: {key}')
        out[key]=value
    return out

def audit(old,new):
    changed = {k:[old.get(k,'n'),new.get(k,'n')] for k in sorted(old.keys() | new.keys()) if old.get(k,'n')!=new.get(k,'n')}
    protected = re.compile(r'^CONFIG_(SECURITY(?:_|$)|SELINUX|SECCOMP|STRICT_|DEBUG_RODATA|ARM64_(?:PAN|UAO|SW_TTBR0_PAN|[0-9]+K_PAGES|VA_BITS|SVE|SME)|CPU_BIG_ENDIAN|MODULE_SIG|MODULES$|MODVERSIONS$|DM_VERITY|FS_ENCRYPTION|EXT4_FS|F2FS_FS|BLK_DEV_DM|INITRAMFS_SOURCE|CMDLINE)')
    forbidden = {k:v for k,v in changed.items() if protected.search(k) and k not in ('CONFIG_ARM64_SVE_EMULATION',)}
    if forbidden:
        raise ValueError('Unexpected protected configuration changes: '+json.dumps(forbidden))
    if new.get('CONFIG_ARM64')!='y' or new.get('CONFIG_ARM64_SVE')=='y' or new.get('CONFIG_ARM64_SME')=='y':
        raise ValueError('Unsupported architecture configuration')
    if any('a20s.'+name+'=' in new.get('CONFIG_CMDLINE','') for name in ('mops','sve')):
        raise ValueError('Built-in translator boot flags forbidden')
    return changed

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('original',type=Path);p.add_argument('built',type=Path);p.add_argument('report',type=Path)
    a=p.parse_args()
    try:
        changed=audit(config(a.original),config(a.built))
        a.report.write_text(json.dumps(changed,indent=2)+'\n')
    except (ValueError,OSError) as exc: p.error(str(exc))
