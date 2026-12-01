#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import tempfile
import unittest

root=Path(__file__).resolve().parent
def load(name):
    spec=importlib.util.spec_from_file_location(name,root/(name+'.py'))
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
verify=load('verify-config')
apply=load('apply-patches')

class SafetyTests(unittest.TestCase):
    def test_preserve_config(self):
        original={'CONFIG_ARM64':'y','CONFIG_SECURITY_SELINUX':'y','CONFIG_MODULES':'y'}
        patched={**original,'CONFIG_ARM64_SVE_EMULATION':'y','CONFIG_KSU':'y'}
        self.assertEqual(len(verify.audit(original,patched)),2)
        for key in ('CONFIG_SECURITY_SELINUX','CONFIG_MODULES'):
            with self.assertRaises(ValueError):
                verify.audit(original,{**patched,key:'n'})
        with self.assertRaises(ValueError):
            verify.audit(original,{**patched,'CONFIG_CMDLINE':'"a20s.sve=1"'})
    def test_original_config_duplicate_assignments(self):
        self.assertEqual(verify.parse_config('CONFIG_ARM64=y\nCONFIG_ARM64=y\n'), {'CONFIG_ARM64':'y'})
        for data in ('CONFIG_ARM64=y\n# CONFIG_ARM64 is not set\n',
                     'CONFIG_ARM64_SVE=y\nCONFIG_ARM64_SVE=n\n'):
            with self.assertRaises(ValueError):
                verify.parse_config(data)
    def test_source_conflict_is_atomic(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d)
            files={'Makefile':'VERSION = 4\n',
                   'arch/arm64/Kconfig':'# source\n',
                   'arch/arm64/kernel/Makefile':'# source\n',
                   'arch/arm64/include/asm/traps.h':'register_undef_hook arm64_notify_segfault struct undef_hook instr_mask pstate_mask',
                   'arch/arm64/include/asm/fpsimd.h':'fpsimd_preserve_current_state fpsimd_update_current_state struct fpsimd_state vregs',
                   'arch/arm64/include/asm/processor.h':'struct fpsimd_state fpsimd_state USER_DS',
                   'arch/arm64/include/asm/uaccess.h':'segment_eq get_fs get_user put_user',
                   'arch/arm64/kernel/sve_emu.c':'existing different file'}
            for name,content in files.items():
                p=r/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(content)
            with self.assertRaises(ValueError): apply.apply(r,root)
            self.assertFalse((r/'arch/arm64/kernel/mops_emu.c').exists())
            for name,content in files.items(): self.assertEqual((r/name).read_text(),content)
            (r/'arch/arm64/kernel/sve_emu.c').unlink()
            apply.apply(r,root)
            before=(r/'arch/arm64/Kconfig').read_bytes()
            apply.apply(r,root)
            self.assertEqual(before,(r/'arch/arm64/Kconfig').read_bytes())
if __name__=='__main__': unittest.main()
