# Experimental ARM64 MOPS emulation

The A20s kernel can compile a limited EL0 instruction emulator with
CONFIG_ARM64_MOPS_EMULATION=y. It is off at runtime unless the kernel command
line contains a20s.mops=1. It does not modify HWCAP or CPU identification.

Supported: ordinary CPYFP/CPYFM/CPYFE and SETP/SETM/SETE using option B
(advancing pointers, nonnegative remaining length). The handler uses normal
checked user accesses, at most one page per trap, and reports faults through
the existing ARM64 fault notification helper. The main stage can return to
the same instruction for another page. The existing undefined-instruction
handler rejects unimplemented encodings.

Not implemented: overlapping memmove CPYP/CPYM/CPYE, hinted and tag-setting
forms, full architecture exception semantics, SVE/SVE2/SME register state,
vector/matrix execution or their signal/ptrace ABIs. This is not full FEAT_MOPS
and must never advertise HWCAP2_MOPS. Performance and real device behavior
are untested. Kernel mode and AArch32 are deliberately excluded.

The host test runs the actual C handler using mocked kernel interfaces.
It checks register updates, bytes copied or filled, page boundaries, fault
progress, rejected instructions and opt-in registration. It cannot validate
real EL0 exception delivery, uaccess, page faults or kernel compilation.

Run: bash scripts/a20s/test-mops-emu.sh

Architecture references:
https://www.scs.stanford.edu/~zyedidia/arm64/cpyfp.html
https://www.scs.stanford.edu/~zyedidia/arm64/setp.html
