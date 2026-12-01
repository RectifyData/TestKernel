# A20s experimental scalar ISA translator

The boot log reports fatal SIGILL in PID 1 after mounting system.
The supplied init, linker64 and libc.so disassemblies contain 3, 609
and 515 scalar LSE/RCpc instructions respectively. The masks match
all of those occurrences; this does not establish which instruction
actually executed at the crash PC.

Implemented: CAS, SWP, LDADD, LDCLR, LDEOR, LDSET (including store
aliases and acquire/release variants), LDAPR/B/H; 8/16/32/64-bit operands.
Native LL/SC is used for atomic RMW, with deliberately stronger ordering.
No fake HWCAP or version advertisement. Other instructions, including
CASP, signed/unsigned min/max RMW, RCpc2 unscaled operations and SVE,
are not implemented by this translator. Existing MOPS remains separate.

Kernel switch: CONFIG_ARM64_LEGACY_ISA_EMULATION=y.
Boot argument a20s.isa=0 disables it. Preserve known-good boot backup.
The previous AnyKernel ZIP is not updated by this source change.

The build checks the linked handler and creates a static isa-smoke ELF.
After booting Android, run:
    adb push isa-smoke /data/local/tmp/isa-smoke
    adb shell chmod 755 /data/local/tmp/isa-smoke
    adb shell '/data/local/tmp/isa-smoke; echo $?'
Expected exit 0. Cases 1..8 identify incorrect results. SIGILL means
an opcode remained unsupported. This smoke test does not certify
multithreaded contention, COW, inaccessible mappings, fault delivery,
or memory ordering; those require separate hardware tests.

No hardware boot verification. Retain PID 1 opcode diagnostics and
capture last_kmsg after a failed boot. Do not skip unknown opcodes.
