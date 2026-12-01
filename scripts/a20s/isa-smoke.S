/* SPDX-License-Identifier: GPL-2.0 */
/* Standalone AArch64 ELF; raw opcodes work with the old assembler.
 * Exit 0 = pass, 1..8 = failed case. No Android libc dependency.
 * Run only on booted hardware or an AArch64 test userspace.
 */
.text
.global _start
_start:
    sub sp, sp, #16
    mov x0, sp
    mov x3, #10
    str x3, [x0]
    mov x4, #1
    mov x1, #7
    .inst 0xf8e10002 // ldaddal x1, x2, [x0]
    cmp x2, #10
    b.ne fail
    .inst 0xf8bfc002 // ldapr x2, [x0]
    cmp x2, #17
    b.ne fail
    mov x4, #2
    mov x1, #17
    mov x2, #42
    .inst 0xc8e1fc02 // casal x1, x2, [x0]
    cmp x1, #17
    b.ne fail
    .inst 0xf8bfc002
    cmp x2, #42
    b.ne fail
    mov x4, #3
    mov x1, #17
    mov x2, #99
    .inst 0xc8e1fc02
    cmp x1, #42
    b.ne fail
    .inst 0xf8bfc002
    cmp x2, #42
    b.ne fail
    mov x4, #4
    mov x1, #3
    .inst 0xf8e18002 // swpal x1, x2, [x0]
    cmp x2, #42
    b.ne fail
    mov w1, #1
    .inst 0x38211002 // ldclrb w1, w2, [x0]
    cmp w2, #3
    b.ne fail
    .inst 0x38bfc002 // ldaprb w2, [x0]
    cmp w2, #2
    b.ne fail
    mov x4, #5
    mov w1, #4
    .inst 0x78213002 // ldseth w1, w2, [x0]
    cmp w2, #2
    b.ne fail
    .inst 0x78bfc002 // ldaprh w2, [x0]
    cmp w2, #6
    b.ne fail
    mov x4, #6
    mov w1, #3
    .inst 0xb821001f // stadd w1, [x0]
    .inst 0xb8bfc002 // ldapr w2, [x0]
    cmp w2, #9
    b.ne fail
    mov x4, #7
    mov w1, #1
    .inst 0xb8212002 // ldeor w1, w2, [x0]
    cmp w2, #9
    b.ne fail
    .inst 0xb8bfc002
    cmp w2, #8
    b.ne fail
    mov x4, #8
    .inst 0xf8bfc01f // ldapr xzr, [x0]
    mov x0, #0
    b done
fail:
    mov x0, x4
done:
    mov x8, #93
    svc #0
.section .note.GNU-stack,"",%progbits
