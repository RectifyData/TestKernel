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

static int sve_emu_handler(struct pt_regs *regs, u32 insn)
{
	unsigned int d = insn & 31, n = (insn >> 5) & 31;
	unsigned int m = (insn >> 16) & 31;
	unsigned int op = insn & 0xffe0fc00U;
	unsigned long result;
	int imm;
	struct fpsimd_state *state;
	__uint128_t a, b, c;

	if (!user_mode(regs) || compat_user_mode(regs) ||
	    !segment_eq(get_fs(), USER_DS))
		return 1;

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
	switch (op) {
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
	case 0x04203800U: a ^= b ^ c; break;
	case 0x04603800U: a ^= b & ~c; break;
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
	SVE_HOOK(0xffe0fc00U, 0x04203800U),
	SVE_HOOK(0xffe0fc00U, 0x04603800U),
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
