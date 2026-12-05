/*
 * Copyright (C) 2014-2016 Pratyush Anand <panand@redhat.com>
 *
 * This program is free software; you can redistribute it and/or modify
 * it under the terms of the GNU General Public License version 2 as
 * published by the Free Software Foundation.
 */
#include <linux/highmem.h>
#include <linux/init.h>
#include <linux/kernel.h>
#include <linux/mm.h>
#include <linux/ptrace.h>
#include <linux/uprobes.h>

#include <asm/compat.h>
#include <asm/kprobes.h>

#include "decode-insn.h"

#define UPROBE_INV_FAULT_CODE	UINT_MAX

void arch_uprobe_copy_ixol(struct page *page, unsigned long vaddr,
			   void *src, unsigned long len)
{
	void *xol_page_kaddr = kmap_atomic(page);
	void *dst = xol_page_kaddr + (vaddr & ~PAGE_MASK);

	/*
	 * kmap_atomic() already disables preemption and page faults until
	 * kunmap_atomic(); do not nest an extra preempt count here.
	 */
	memcpy(dst, src, len);
	flush_uprobe_xol_access(page, vaddr, dst, len);
	kunmap_atomic(xol_page_kaddr);
}

unsigned long uprobe_get_swbp_addr(struct pt_regs *regs)
{
	return instruction_pointer(regs);
}

int arch_uprobe_analyze_insn(struct arch_uprobe *auprobe, struct mm_struct *mm,
			     unsigned long addr)
{
	/*
	 * This first AArch64 Uprobes implementation uses 4-byte A64
	 * instructions. Do not install it into a compat AArch32 process,
	 * whose instruction and breakpoint encodings are different.
	 */
#ifdef CONFIG_COMPAT
	if (is_compat_task())
		return -ENOTSUPP;
#endif
	(void)mm;

	if (!IS_ALIGNED(addr, AARCH64_INSN_SIZE))
		return -EINVAL;

	switch (arm_probe_decode_insn(
		le32_to_cpu(*(kprobe_opcode_t *)&auprobe->insn[0]),
		&auprobe->api)) {
	case INSN_REJECTED:
		return -EINVAL;
	case INSN_GOOD_NO_SLOT:
		auprobe->simulate = true;
		break;
	case INSN_GOOD:
	default:
		break;
	}

	return 0;
}

int arch_uprobe_pre_xol(struct arch_uprobe *auprobe, struct pt_regs *regs)
{
	struct uprobe_task *utask = current->utask;

	/* Preserve the fault state of the task across out-of-line execution. */
	utask->autask.saved_fault_code = current->thread.fault_code;
	current->thread.fault_code = UPROBE_INV_FAULT_CODE;

	instruction_pointer_set(regs, utask->xol_vaddr);
	user_enable_single_step(current);

	return 0;
}

int arch_uprobe_post_xol(struct arch_uprobe *auprobe, struct pt_regs *regs)
{
	struct uprobe_task *utask = current->utask;

	WARN_ON_ONCE(current->thread.fault_code != UPROBE_INV_FAULT_CODE);
	current->thread.fault_code = utask->autask.saved_fault_code;
	instruction_pointer_set(regs, utask->vaddr + AARCH64_INSN_SIZE);
	user_disable_single_step(current);

	return 0;
}

bool arch_uprobe_xol_was_trapped(struct task_struct *task)
{
	return task->thread.fault_code != UPROBE_INV_FAULT_CODE;
}

bool arch_uprobe_skip_sstep(struct arch_uprobe *auprobe, struct pt_regs *regs)
{
	kprobe_opcode_t insn;
	unsigned long addr;

	if (!auprobe->simulate)
		return false;

	insn = le32_to_cpu(*(kprobe_opcode_t *)&auprobe->insn[0]);
	addr = instruction_pointer(regs);
	if (auprobe->api.handler)
		auprobe->api.handler(insn, addr, regs);

	return true;
}

void arch_uprobe_abort_xol(struct arch_uprobe *auprobe, struct pt_regs *regs)
{
	struct uprobe_task *utask = current->utask;

	current->thread.fault_code = utask->autask.saved_fault_code;
	instruction_pointer_set(regs, utask->vaddr);
	user_disable_single_step(current);
}

bool arch_uretprobe_is_alive(struct return_instance *ret, enum rp_check ctx,
			     struct pt_regs *regs)
{
	/*
	 * A direct branch into an assembly label can reuse the same stack
	 * pointer. Keep chained return instances alive until their trampoline
	 * has had a chance to report them.
	 */
	if (ctx == RP_CHECK_CHAIN_CALL)
		return regs->sp <= ret->stack;

	return regs->sp < ret->stack;
}

unsigned long
arch_uretprobe_hijack_return_addr(unsigned long trampoline_vaddr,
				  struct pt_regs *regs)
{
	unsigned long original = procedure_link_pointer(regs);

	procedure_link_pointer_set(regs, trampoline_vaddr);
	return original;
}

int arch_uprobe_exception_notify(struct notifier_block *self,
				 unsigned long val, void *data)
{
	return NOTIFY_DONE;
}

static int __kprobes uprobe_breakpoint_handler(struct pt_regs *regs,
					       unsigned int esr)
{
	if (user_mode(regs) && uprobe_pre_sstep_notifier(regs))
		return DBG_HOOK_HANDLED;

	return DBG_HOOK_ERROR;
}

static int __kprobes uprobe_single_step_handler(struct pt_regs *regs,
						unsigned int esr)
{
	struct uprobe_task *utask = current->utask;

	if (user_mode(regs)) {
		WARN_ON(utask &&
			(instruction_pointer(regs) != utask->xol_vaddr +
						      AARCH64_INSN_SIZE));
		if (uprobe_post_sstep_notifier(regs))
			return DBG_HOOK_HANDLED;
	}

	return DBG_HOOK_ERROR;
}

static struct break_hook uprobes_break_hook = {
	.esr_mask = BRK64_ESR_MASK,
	.esr_val = BRK64_ESR_UPROBES,
	.fn = uprobe_breakpoint_handler,
};

static struct step_hook uprobes_step_hook = {
	.fn = uprobe_single_step_handler,
};

static int __init arch_init_uprobes(void)
{
	register_break_hook(&uprobes_break_hook);
	register_step_hook(&uprobes_step_hook);
	return 0;
}
device_initcall(arch_init_uprobes);
