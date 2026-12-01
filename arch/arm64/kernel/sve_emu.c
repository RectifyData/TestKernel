/* SPDX-License-Identifier: GPL-2.0 */
/* Experimental fixed-VL=128 SVE/SVE2 subset. No capability advertisement. */
#include <linux/init.h>
#include <linux/kernel.h>
#include <linux/preempt.h>
#include <linux/sched.h>
#include <linux/uaccess.h>
#include <asm/fpsimd.h>
#include <asm/ptrace.h>
#include <asm/traps.h>

#define SVE_VL_BYTES 16
#define SVE_PL_BYTES 2
#define SVE_ADDR_MASK 0x00ffffffffffffffUL
#define SVE_USER_TOP 0x0080000000000000UL

/* Scalar lane arithmetic, modulo the element width; never use kernel NEON. */
static __uint128_t sve_lanes(u32 op, unsigned int bits, __uint128_t b,
			     __uint128_t c, unsigned long scalar)
{
	__uint128_t out = 0;
	unsigned long mask = ~0UL >> (64 - bits);
	unsigned int i;
	for (i = 0; i < 128; i += bits) {
		unsigned long x = (unsigned long)(c >> i) & mask;
		unsigned long y = (unsigned long)(b >> i) & mask;
		unsigned long v = 0;
		switch (op) {
		case 0x04200000U: v = x + y; break;
		case 0x04200400U: v = x - y; break;
		case 0x04206000U: v = x * y; break;
		case 0x05203800U: v = scalar; break;
		case 0x05383800U: v = (unsigned long)(c >> (128 - bits - i)); break;
		case 0x4520f400U: v = x ^ ((y << 1) | (y >> 63)); break;
		}
		out |= (__uint128_t)(v & mask) << i;
	}
	return out;
}

/* A failed load leaves the destination unchanged. Stores can complete
 * partially as specified for byte-wise vector accesses. Do not hold
 * preemption disabled across potentially sleeping user accesses.
 */
static int sve_mem(struct pt_regs *regs, u32 insn, bool store)
{
	unsigned int d = insn & 31, n = (insn >> 5) & 31, i;
	int imm = (((insn >> 16) & 63) << 3) | ((insn >> 10) & 7);
	unsigned long base = n == 31 ? regs->sp : regs->regs[n], addr;
	__uint128_t value = 0;
	struct fpsimd_state *state;
	u8 byte;

	if (imm & 256)
		imm -= 512;
	if (n == 31 && (base & 15))
		return 1;
	/* This device enables TCR_TBI0: strip only the ignored top byte.
	 * Do not turn upper-half addresses into valid user addresses.
	 * Invalid addresses fault as memory accesses, not illegal opcodes.
	 */
	base &= SVE_ADDR_MASK;
	if (base >= SVE_USER_TOP ||
	    (imm < 0 && base < (unsigned long)(-imm * 16)) ||
	    (imm >= 0 && (unsigned long)(imm * 16) >= SVE_USER_TOP - base)) {
		arm64_notify_segfault(regs, base);
		return 0;
	}
	addr = base + (long)imm * 16;

	if (store) {
		preempt_disable();
		fpsimd_preserve_current_state();
		value = current->thread.fpsimd_state.vregs[d];
		preempt_enable();
	}
	for (i = 0; i < 16; ++i) {
		if (addr + i >= SVE_USER_TOP)
			goto fault;
		if (store) {
			byte = (u8)(value >> (8 * i));
			if (put_user(byte, (u8 __user *)(addr + i)))
				goto fault;
		} else {
			if (get_user(byte, (u8 __user *)(addr + i)))
				goto fault;
			value |= (__uint128_t)byte << (8 * i);
		}
	}
	if (!store) {
		preempt_disable();
		fpsimd_preserve_current_state();
		state = &current->thread.fpsimd_state;
		state->vregs[d] = value;
		fpsimd_update_current_state(state);
		preempt_enable();
	}
	regs->pc += 4;
	return 0;
fault:
	arm64_notify_segfault(regs, addr + i);
	return 0;
}

static int sve_signed_imm5(unsigned int value)
{
	return (int)(value & 15) - (int)(value & 16);
}

static __uint128_t sve_index(unsigned int bits, int first, int step)
{
	__uint128_t result = 0;
	unsigned long mask = ~0UL >> (64 - bits);
	unsigned int i;

	for (i = 0; i < 128 / bits; ++i)
		result |= (__uint128_t)((unsigned long)(first + (int)i * step) & mask)
			<< (i * bits);
	return result;
}

static int sve_emu_handler(struct pt_regs *regs, u32 insn)
{
	unsigned int d = insn & 31, n = (insn >> 5) & 31;
	unsigned int m = (insn >> 16) & 31;
	unsigned int op = insn & 0xffe0fc00U;
	unsigned long result, scalar;
	unsigned int bits = 8U << ((insn >> 22) & 3);
	int imm;
	struct fpsimd_state *state;
	__uint128_t a, b, c;

	if (!user_mode(regs) || compat_user_mode(regs) ||
	    !segment_eq(get_fs(), USER_DS))
		return 1;

	if ((insn & 0xffc0e000U) == 0x85804000U)
		return sve_mem(regs, insn, false);
	if ((insn & 0xffc0e000U) == 0xe5804000U)
		return sve_mem(regs, insn, true);
	if ((insn & 0xff30ffe0U) == 0x0420e3e0U ||
	    (insn & 0xff30ffe0U) == 0x0430e3e0U) {
		/* CNT/INC, ALL pattern only, multiplier 1..16. */
		result = (128 / bits) * (1 + ((insn >> 16) & 15));
		if (d != 31) {
			if (insn & 0x00100000U)
				result += regs->regs[d];
			regs->regs[d] = result;
		}
		goto handled;
	}

	imm = (insn >> 5) & 63;
	if (imm & 32)
		imm -= 64;
	if ((insn & 0xfffff800U) == 0x04bf5000U) {
		if (d != 31)
			regs->regs[d] = (long)imm * SVE_VL_BYTES;
		goto handled;
	}
	if ((insn & 0xffe0f800U) == 0x04205000U ||
	    (insn & 0xffe0f800U) == 0x04605000U) {
		result = m == 31 ? regs->sp : regs->regs[m];
		result += (long)imm * ((insn & 0x00400000U) ?
				       SVE_PL_BYTES : SVE_VL_BYTES);
		if (d == 31)
			regs->sp = result;
		else
			regs->regs[d] = result;
		goto handled;
	}

	/* Only operations whose entire architectural state fits in existing
	 * FPSIMD registers are accepted. At VL=128, Z and V registers alias.
	 * No independent predicates, FFR, streaming or matrix state exists.
	 */
	if ((insn & 0xfffffc00U) == 0x0420bc00U)
		op = 0x0420bc00U;
	if ((insn & 0xff20fc00U) == 0x04200000U ||
	    (insn & 0xff20fc00U) == 0x04200400U ||
	    (insn & 0xff20fc00U) == 0x04206000U)
		op = insn & 0xff20fc00U;
	if ((insn & 0xff3ffc00U) == 0x05203800U ||
	    (insn & 0xff3ffc00U) == 0x05383800U)
		op = insn & 0xff3ffc00U;
	if ((insn & 0xff20fc00U) == 0x04204000U)
		op = 0x04204000U; /* INDEX immediate, immediate */
	if ((insn & 0xff3fc000U) == 0x2538c000U) {
		/* DUP signed imm8, optionally shifted left eight bits. */
		if (bits == 8 && (insn & 0x2000U))
			return 1;
		op = 0x2538c000U;
	}
	switch (op) {
	case 0x04204000U: /* INDEX immediates */
	case 0x2538c000U: /* DUP immediate */
	case 0x04e03000U: /* BIC */
	case 0x04200000U: /* ADD */
	case 0x04200400U: /* SUB */
	case 0x04206000U: /* MUL */
	case 0x05203800U: /* DUP scalar */
	case 0x05383800U: /* REV elements */
	case 0x4520f400U: /* RAX1 */
	case 0x04203c00U: /* BSL */
	case 0x0420bc00U: /* MOVPRFX (unpredicated) */
	case 0x04203000U: /* AND */
	case 0x04603000U: /* ORR */
	case 0x04a03000U: /* EOR */
	case 0x04203800U: /* SVE2 EOR3 */
	case 0x04603800U: /* SVE2 BCAX */
		break;
	default:
		return 1;
	}

	/* Keep the live FPSIMD image and the current task's saved image
	 * synchronized across scheduling and signal delivery.
	 */
	preempt_disable();
	fpsimd_preserve_current_state();
	state = &current->thread.fpsimd_state;
	a = state->vregs[d];
	b = state->vregs[m];
	c = state->vregs[n];
	switch (op) {
	case 0x0420bc00U: a = c; break;
	case 0x04203000U: a = b & c; break;
	case 0x04603000U: a = b | c; break;
	case 0x04a03000U: a = b ^ c; break;
	case 0x04e03000U: a = c & ~b; break;
	case 0x04204000U: a = sve_index(bits, sve_signed_imm5(n), sve_signed_imm5(m)); break;
	case 0x2538c000U:
		imm = (insn >> 5) & 255;
		if (imm & 128)
			imm -= 256;
		scalar = (unsigned long)(long)imm;
		if (insn & 0x2000U)
			scalar <<= 8;
		a = sve_lanes(0x05203800U, bits, b, c, scalar);
		break;
	case 0x04203800U: a ^= b ^ c; break;
	case 0x04603800U: a ^= b & ~c; break;
	case 0x04203c00U: a = (a & c) | (b & ~c); break;
	case 0x4520f400U: bits = 64; /* fall through */
	default: a = sve_lanes(op, bits, b, c, n == 31 ? regs->sp : regs->regs[n]); break;
	}
	state->vregs[d] = a;
	fpsimd_update_current_state(state);
	preempt_enable();

handled:
	regs->pc += 4;
	return 0;
}

#define SVE_HOOK(mask, value) { .instr_mask = (mask), .instr_val = (value), \
	.pstate_mask = PSR_MODE_MASK | PSR_MODE32_BIT, \
	.pstate_val = PSR_MODE_EL0t, .fn = sve_emu_handler }

static struct undef_hook sve_emu_hooks[] = {
	SVE_HOOK(0xfffff800U, 0x04bf5000U),
	SVE_HOOK(0xffe0f800U, 0x04205000U),
	SVE_HOOK(0xffe0f800U, 0x04605000U),
	SVE_HOOK(0xfffffc00U, 0x0420bc00U),
	SVE_HOOK(0xffe0fc00U, 0x04203000U),
	SVE_HOOK(0xffe0fc00U, 0x04603000U),
	SVE_HOOK(0xffe0fc00U, 0x04a03000U),
	SVE_HOOK(0xffe0fc00U, 0x04e03000U),
	SVE_HOOK(0xff20fc00U, 0x04204000U),
	SVE_HOOK(0xff3fc000U, 0x2538c000U),
	SVE_HOOK(0xffe0fc00U, 0x04203800U),
	SVE_HOOK(0xffe0fc00U, 0x04603800U),
	SVE_HOOK(0xff20fc00U, 0x04200000U),
	SVE_HOOK(0xff20fc00U, 0x04200400U),
	SVE_HOOK(0xff20fc00U, 0x04206000U),
	SVE_HOOK(0xff3ffc00U, 0x05203800U),
	SVE_HOOK(0xff3ffc00U, 0x05383800U),
	SVE_HOOK(0xffe0fc00U, 0x4520f400U),
	SVE_HOOK(0xffe0fc00U, 0x04203c00U),
	SVE_HOOK(0xffc0e000U, 0x85804000U),
	SVE_HOOK(0xffc0e000U, 0xe5804000U),
	SVE_HOOK(0xff30ffe0U, 0x0420e3e0U),
	SVE_HOOK(0xff30ffe0U, 0x0430e3e0U),
};

static bool sve_emu_enabled;
static int __init sve_emu_setup(char *arg)
{
	return arg ? kstrtobool(arg, &sve_emu_enabled) : -EINVAL;
}
early_param("a20s.sve", sve_emu_setup);

static int __init sve_emu_init(void)
{
	unsigned int i;

	if (!sve_emu_enabled)
		return 0;
	for (i = 0; i < ARRAY_SIZE(sve_emu_hooks); ++i)
		register_undef_hook(&sve_emu_hooks[i]);
	pr_info("ARM64: experimental 128-bit EL0 SVE/SVE2 subset enabled\n");
	return 0;
}
late_initcall(sve_emu_init);
