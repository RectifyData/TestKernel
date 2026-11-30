# Experimental EL0 ISA emulation

Compile CONFIG_ARM64_MOPS_EMULATION=y and CONFIG_ARM64_SVE_EMULATION=y.
Both handlers are disabled at runtime by default. Enable separately using
a20s.mops=1 and a20s.sve=1 on the kernel command line.

## MOPS
Ordinary CPYFP/CPYFM/CPYFE, CPYP/CPYM/CPYE and SETP/SETM/SETE, option B.
CPYP selects reverse copying for overlapping ranges where the destination
is higher than the source, and prepares end pointers without memory access.
Each later trap copies at most one page with normal checked user accesses.
This is a subset, not full FEAT_MOPS: hinted/tagged variants, tagged-address
overlap semantics and full architectural exception/restart semantics are not
implemented. Real EL0 fault/restart behavior needs hardware testing.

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

The extended handlers reject tagged addresses and pointer wraparound rather
than emulating unsupported address tag semantics. Whole-vector loads commit
only after successful reads; stores preserve byte-wise fault behavior.

A20s-specific additions: DUP uses SP/WSP for register encoding 31, not zero.
INDEX immediate operands are sign-extended and each lane wraps to its element
width. The byte-sized shifted DUP encoding is rejected. New opcode fixtures
were independently assembled with Clang 17. Predicate and SME state are unchanged.
