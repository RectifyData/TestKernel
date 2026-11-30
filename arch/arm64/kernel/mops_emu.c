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

/* Option B: positive remaining count, direction encoded in PSTATE.N.
 * Ordinary CPY, CPYF and SET only; no tag-setting or hinted forms.
 */
static int mops_handler(struct pt_regs *regs, u32 insn)
{
	unsigned int d = insn & 31, n = (insn >> 5) & 31;
	unsigned int s = (insn >> 16) & 31;
	unsigned int stage;
	bool fill = false, move = false, backward = false;
	unsigned long dst, src = 0, remaining, todo, done = 0;
	u8 value = 0;

	if (!user_mode(regs) || compat_user_mode(regs) ||
	    !segment_eq(get_fs(), USER_DS))
		return 1;

	switch (insn & MOPS_MASK) {
	case 0x19000400: stage = 0; break;
	case 0x19400400: stage = 1; break;
	case 0x19800400: stage = 2; break;
	case 0x1d000400: stage = 0; move = true; break;
	case 0x1d400400: stage = 1; move = true; break;
	case 0x1d800400: stage = 2; move = true; break;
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
		remaining = min(remaining, move ? 0x007fffffffffffffUL : (unsigned long)LONG_MAX);
	} else if (!(regs->pstate & PSR_C_BIT) ||
		   remaining > (move ? 0x007fffffffffffffUL : (unsigned long)LONG_MAX) ||
		   (!move && (regs->pstate & PSR_N_BIT))) {
		return 1;
	}

	dst = regs->regs[d];
	if (fill)
		value = s == 31 ? 0 : (u8)regs->regs[s];
	else
		src = regs->regs[s];

	/* Tagged addresses have different overlap semantics. Refuse them rather
	 * than choosing the wrong copy direction or crossing a tag boundary.
	 */
	if ((dst >> 56) || (!fill && (src >> 56)))
		return 1;

	/* CPYP prepares direction and end pointers without touching memory.
	 * This avoids a partially completed reverse prologue on fault/retry.
	 */
	if (move && !stage) {
		if (remaining && (dst > ULONG_MAX - remaining || src > ULONG_MAX - remaining ||
				  ((dst + remaining) >> 56) || ((src + remaining) >> 56)))
			return 1;
		backward = dst > src && dst - src < remaining;
		regs->regs[n] = remaining;
		if (backward) {
			regs->regs[d] = dst + remaining;
			regs->regs[s] = src + remaining;
		}
		regs->pstate = (regs->pstate & ~MOPS_NZCV) | PSR_C_BIT |
			(backward ? PSR_N_BIT : 0);
		regs->pc += 4;
		return 0;
	}
	backward = move && (regs->pstate & PSR_N_BIT);
	if (remaining && (backward ? (dst < remaining || src < remaining) :
			  (dst > ULONG_MAX - remaining || ((dst + remaining) >> 56) ||
			   (!fill && (src > ULONG_MAX - remaining || ((src + remaining) >> 56))))))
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
		unsigned long read_addr = backward ? src - 1 : src;
		unsigned long write_addr = backward ? dst - 1 : dst;
		if (!fill && get_user(value, (u8 __user *)read_addr)) {
			arm64_notify_segfault(regs, read_addr);
			return 0;
		}
		if (put_user(value, (u8 __user *)write_addr)) {
			arm64_notify_segfault(regs, write_addr);
			return 0;
		}
		dst = backward ? dst - 1 : dst + 1;
		regs->regs[d] = dst;
		if (!fill) {
			src = backward ? src - 1 : src + 1;
			regs->regs[s] = src;
		}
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
	MOPS_HOOK(0x1d000400), MOPS_HOOK(0x1d400400), MOPS_HOOK(0x1d800400),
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
	pr_info("ARM64: experimental EL0 MOPS copy/move/fill enabled\n");
	return 0;
}
late_initcall(mops_init);
