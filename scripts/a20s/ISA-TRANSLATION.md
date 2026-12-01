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
Expected exit 0. Cases 1..13 identify incorrect results. SIGILL means
an opcode remained unsupported. This smoke test does not certify
multithreaded contention, COW, inaccessible mappings, fault delivery,
or memory ordering; those require separate hardware tests.

No hardware boot verification. Retain PID 1 opcode diagnostics and
capture last_kmsg after a failed boot. Do not skip unknown opcodes.

## SELinux compiler diagnosis

The device boot log reached first-stage init and invoked secilc, which returned
255 with a duplicate felicalock alias. That does not establish an emulator
fault; preserve the original policy. The scalar handler now logs the first
successful instruction for each opcode family and operand width in secilc,
plus rate-limited access failures. Look for `A20S ISA secilc:` and
`A20S ISA fault:` in last_kmsg. IRQs are masked only around a maximum of
eight exclusive attempts, never during VMA lookup or demand paging.
The smoke test also checks narrow CAS masking and overlapping operands.
Full compilation and on-device behavior remain to be verified.
