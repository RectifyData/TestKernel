# Experimental EL0 ISA emulation

A20s default config enables only CONFIG_ARM64_MOPS_EMULATION=y.
SVE/SVE2 source is retained but disabled in the A20s build. MOPS runtime
activation is enabled by default. Set a20s.mops=0 on the kernel command
line to disable it for troubleshooting.

## MOPS
Ordinary CPYFP/CPYFM/CPYFE, CPYP/CPYM/CPYE and SETP/SETM/SETE, option B.
CPYP selects reverse copying for overlapping ranges where the destination
is higher than the source, and prepares end pointers without memory access.
Each later trap copies at most one page with normal checked user accesses.
All 108 non-MTE FEAT_MOPS instruction encodings are accepted: 48 CPYF,
48 CPY and 12 SET. All hint variants use checked EL0 access; non-temporal
cache policy is advisory. TBI0 is enabled on this A20s tree; tagged pointers
are compared by canonical address and retain their tags in registers.
SETG requires MTE and is not supported. Full architectural exception/restart
and single-step behavior is not certified. Real EL0 fault/restart behavior
needs hardware testing. Do not advertise HWCAP2_MOPS.

## SVE/SVE2
Fixed 128-bit vector length. Supported SVE: RDVL, ADDVL, ADDPL,
unpredicated MOVPRFX, AND, ORR, EOR, BIC, ADD, SUB, MUL, DUP (scalar and immediate), INDEX (two signed immediates), REV,
CNT/INC (ALL pattern), and whole-vector LDR/STR. Supported SVE2: EOR3,
BCAX, BSL, and optional SHA3-family RAX1.
At 128 bits the vector registers alias FPSIMD; existing per-task FPSIMD
save/load and preemption protection maintain state. No predicate registers,
FFR, predicated operations, predicated vector memory instructions, SVE prctl/signal
or ptrace ABI, or SME. Unsupported encodings still result in SIGILL.
No CPU capabilities are spoofed. This cannot be described as complete SVE.

Host regression: bash scripts/a20s/test-mops-emu.sh.
Host tests exercise actual handlers with mocked kernel interfaces; they do
not validate real trap delivery or kernel/hardware behavior. Instruction
encodings were checked with the AArch64 assembler. Sources:
https://www.scs.stanford.edu/~zyedidia/arm64/cpyp.html
https://www.scs.stanford.edu/~zyedidia/arm64/sveindex.html
https://www.kernel.org/doc/html/latest/arch/arm64/sve.html

MOPS accepts TBI0 user pointer tags, signals invalid canonical addresses,
and preserves the original tags. Forward accesses retain progress on faults. The disabled SVE handler still
rejects tagged addresses. Whole-vector loads commit
only after successful reads; stores preserve byte-wise fault behavior.

A20s-specific additions: DUP uses SP/WSP for register encoding 31, not zero.
INDEX immediate operands are sign-extended and each lane wraps to its element
width. The byte-sized shifted DUP encoding is rejected. New opcode fixtures
were independently assembled with Clang 17. Predicate and SME state are unchanged.
