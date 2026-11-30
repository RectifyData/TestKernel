/* SPDX-License-Identifier: GPL-2.0 */
/* Experimental EL0 MOPS subset for legacy ARM64 CPUs. */
#include <linux/init.h>
#include <linux/kernel.h>
#include <linux/mm.h>
#include <linux/sched.h>
#include <linux/uaccess.h>
#include <asm/ptrace.h>
#include <asm/traps.h>

#define MOPS_MASK 0xffe0fc00U
#define MOPS_NZCV (PSR_N_BIT | PSR_Z_BIT | PSR_C_BIT | PSR_V_BIT)

/* Option B: pointers advance, remaining count is non-negative.
 * Only the six ordinary forward-copy and fill encodings are accepted.
 * Do not claim FEAT_MOPS or emulate tag-setting, reverse or hinted forms.
 */
static int mops_handler(struct pt_regs *regs, u32 insn)
{
	unsigned int d = insn & 31, n = (insn >> 5) & 31;
	unsigned int s = (insn >> 16) & 31;
	unsigned int stage;
	bool fill = false;
	unsigned long dst, src = 0, remaining, todo, done = 0;
	u8 value = 0;

	if (!user_mode(regs) || compat_user_mode(regs) ||
	    !segment_eq(get_fs(), USER_DS))
		return 1;

	switch (insn & MOPS_MASK) {
	case 0x19000400: stage = 0; break;
	case 0x19400400: stage = 1; break;
	case 0x19800400: stage = 2; break;
	case 0x19c00400: stage = 0; fill = true; break;
	case 0x19c04400: stage = 1; fill = true; break;
	case 0x19c08400: stage = 2; fill = true; break;
	default: return 1;
	}
	if (d == 31 || n == 31 || d == n || s == d || s == n ||
	    (!fill && s == 31))
		return 1;

	remaining = regs->regs[n];
	if (!stage) {
		if (remaining > (unsigned long)LONG_MAX)
			remaining = LONG_MAX;
	} else if (!(regs->pstate & PSR_C_BIT) ||
		   remaining > (unsigned long)LONG_MAX) {
		return 1;
	}

	dst = regs->regs[d];
	if (fill)
		value = s == 31 ? 0 : (u8)regs->regs[s];
	else
		src = regs->regs[s];

	/* Reject wraparound before touching memory. */
	if (remaining && (dst > ULONG_MAX - remaining ||
			  (!fill && src > ULONG_MAX - remaining)))
		return 1;

	if (stage == 0)
		todo = min(remaining, PAGE_SIZE - (dst & ~PAGE_MASK));
	else if (stage == 1)
		todo = remaining >= PAGE_SIZE ? PAGE_SIZE : 0;
	else {
		/* A valid sequence leaves less than a page for its epilogue. */
		if (remaining >= PAGE_SIZE)
			return 1;
		todo = remaining;
	}

	/* A trap handles at most one page. Each byte is independently checked
	 * by the normal uaccess machinery; preserve exact progress on faults.
	 */
	regs->regs[n] = remaining;
	while (done < todo) {
		if (!fill && get_user(value, (u8 __user *)src)) {
			arm64_notify_segfault(regs, src);
			return 0;
		}
		if (put_user(value, (u8 __user *)dst)) {
			arm64_notify_segfault(regs, dst);
			return 0;
		}
		regs->regs[d] = ++dst;
		if (!fill)
			regs->regs[s] = ++src;
		regs->regs[n] = --remaining;
		++done;
	}

	if (!stage)
		regs->pstate = (regs->pstate & ~MOPS_NZCV) | PSR_C_BIT;
	/* Repeat main at the same PC while another full page remains. */
	if (stage != 1 || remaining < PAGE_SIZE)
		regs->pc += 4;
	return 0;
}

#define MOPS_HOOK(value) { .instr_mask = MOPS_MASK, .instr_val = (value), \
	.pstate_mask = PSR_MODE_MASK | PSR_MODE32_BIT, \
	.pstate_val = PSR_MODE_EL0t, .fn = mops_handler }

static struct undef_hook mops_hooks[] = {
	MOPS_HOOK(0x19000400), MOPS_HOOK(0x19400400), MOPS_HOOK(0x19800400),
	MOPS_HOOK(0x19c00400), MOPS_HOOK(0x19c04400), MOPS_HOOK(0x19c08400),
};

static bool mops_enabled;
static int __init mops_setup(char *arg)
{
	if (!arg)
		return -EINVAL;
	return kstrtobool(arg, &mops_enabled);
}
early_param("a20s.mops", mops_setup);

static int __init mops_init(void)
{
	unsigned int i;

	if (!mops_enabled)
		return 0;
	for (i = 0; i < ARRAY_SIZE(mops_hooks); ++i)
		register_undef_hook(&mops_hooks[i]);
	pr_info("ARM64: experimental EL0 MOPS forward-copy/fill enabled\n");
	return 0;
}
late_initcall(mops_init);
