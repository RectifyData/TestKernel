// SPDX-License-Identifier: GPL-2.0
/*
 * Experimental AArch64 EL0 scalar LSE / RCpc translation for ARMv8.0.
 * Never advertise new HWCAP bits. Use the hardware exclusive monitor, not
 * a software lock (which would not serialize native userspace atomics).
 */
#include <linux/init.h>
#include <linux/bitops.h>
#include <linux/irqflags.h>
#include <linux/string.h>
#include <asm/debug-monitors.h>
#include <linux/kernel.h>
#include <linux/ratelimit.h>
#include <linux/mm.h>
#include <linux/sched.h>
#include <linux/signal.h>
#include <linux/uaccess.h>
#include <asm/ptrace.h>
#include <asm/traps.h>

#define RCPC_MASK 0x3ffffc00U
#define RCPC_VAL  0x38bfc000U
#define CAS_MASK  0x3fa07c00U
#define CAS_VAL   0x08a07c00U
#define RMW_MASK  0x3f200c00U
#define RMW_VAL   0x38200000U

/* All variants use acquire/release exclusives and a full barrier: stronger
 * ordering than relaxed, acquire-only, release-only or RCpc is intentional.
 * Make bounded exclusive attempts without interruption, then retry EL0.
 * Keep the saved old value separate from the computed store operand.
 * Faultable accesses use the same uaccess/extable pattern as asm/futex.h.
 * The handler holds mmap_sem and disables page faults during the access.
 * Resolve demand paging/COW outside the fault-disabled section and retry.
 */
#define LSE_ATTEMPT(reg, suffix, expr) do {                         \
	uaccess_enable();                                          \
	asm volatile(                                              \
	"1: ldaxr" suffix " %" reg "[old], [%[addr]]\n"              \
	expr "\n"                                                 \
	"2: stlxr" suffix " %w[status], %" reg "[new], [%[addr]]\n"  \
	"dmb ish\n"                                               \
	"3:\n"                                                    \
	".pushsection .fixup,\"ax\"\n"                             \
	".align 2\n"                                              \
	"4: clrex\n"                                              \
	"mov %w[status], %w[fault]\n"                               \
	"b 3b\n"                                                  \
	".popsection\n"                                           \
	_ASM_EXTABLE(1b, 4b) _ASM_EXTABLE(2b, 4b)                    \
	: [status] "=&r" (status), [old] "=&r" (old),               \
	  [new] "=&r" (newval)                                     \
	: [addr] "r" (ptr), [src] "r" (src), [cmp] "r" (expected),  \
	  [fault] "r" (-EFAULT)                                    \
	: "cc", "memory");                                         \
	uaccess_disable();                                         \
} while (0)

#define LSE_BINARY(r, op) op " %" r "[new], %" r "[old], %" r "[src]"
#define LSE_SWAP(r) "mov %" r "[new], %" r "[src]"
/* CAS may write back the old value on compare failure. This also preserves
 * the architectural write-access requirement on that path.
 */
#define LSE_CAS(r) "cmp %" r "[old], %" r "[cmp]\n" \
	"csel %" r "[new], %" r "[src], %" r "[old], eq"

#define LSE_DISPATCH(reg, suffix) do {                             \
	switch (op) {                                             \
	case 0: LSE_ATTEMPT(reg, suffix, LSE_BINARY(reg, "add")); break; \
	case 1: LSE_ATTEMPT(reg, suffix, LSE_BINARY(reg, "bic")); break; \
	case 2: LSE_ATTEMPT(reg, suffix, LSE_BINARY(reg, "eor")); break; \
	case 3: LSE_ATTEMPT(reg, suffix, LSE_BINARY(reg, "orr")); break; \
	case 8: LSE_ATTEMPT(reg, suffix, LSE_SWAP(reg)); break;     \
	case 16: LSE_ATTEMPT(reg, suffix, LSE_CAS(reg)); break;     \
	default: status = -EINVAL; break;                         \
	}                                                         \
} while (0)

#define RCPC_LOAD(reg, suffix) do {                                \
	uaccess_enable();                                         \
	asm volatile(                                             \
	"1: ldar" suffix " %" reg "[old], [%[addr]]\n"              \
	"dmb ish\n"                                              \
	"2:\n"                                                    \
	".pushsection .fixup,\"ax\"\n"                             \
	".align 2\n"                                              \
	"3: mov %w[status], %w[fault]\n"                            \
	"b 2b\n"                                                  \
	".popsection\n"                                           \
	_ASM_EXTABLE(1b, 3b)                                        \
	: [old] "=&r" (old), [status] "+&r" (status)                \
	: [addr] "r" (ptr), [fault] "r" (-EFAULT)                   \
	: "memory");                                               \
	uaccess_disable();                                         \
} while (0)

static unsigned long isa_reg(const struct pt_regs *regs, unsigned int r)
{
	return r == 31 ? 0 : regs->regs[r];
}

/* Only one successful trace per instruction family/width in secilc.
 * Do not log user memory contents; this is an early boot diagnostic.
 */
static DECLARE_BITMAP(secilc_seen, 72);

static int isa_emu_handler(struct pt_regs *regs, u32 insn)
{
	unsigned int size = 1U << (insn >> 30);
	unsigned int rn = (insn >> 5) & 31, rs = (insn >> 16) & 31;
	unsigned int rt = insn & 31, dst = rt, op = 0, attempt, retry;
	unsigned long irqflags;
	unsigned int trace_bit;
	bool trace_secilc = !strcmp(current->comm, "secilc");
	struct mm_struct *mm = current->mm;
	struct vm_area_struct *vma;
	unsigned long required;
	unsigned long addr, base, mask;
	unsigned long old = 0, newval, src = 0, expected = 0;
	void __user *ptr;
	int status = 0;
	bool rcpc = (insn & RCPC_MASK) == RCPC_VAL;

	if (!user_mode(regs) || compat_user_mode(regs) ||
	    !mm || !segment_eq(get_fs(), USER_DS))
		return 1;

	mask = ~0UL >> (64 - size * 8);
	if (!rcpc) {
		if ((insn & CAS_MASK) == CAS_VAL) {
			op = 16;
			dst = rs;
			expected = isa_reg(regs, rs) & mask;
			src = isa_reg(regs, rt) & mask;
		} else if ((insn & RMW_MASK) == RMW_VAL) {
			op = (insn >> 12) & 15;
			if (op > 3 && op != 8)
				return 1;
			src = isa_reg(regs, rs) & mask;
		} else {
			return 1;
		}
	}

	base = rn == 31 ? regs->sp : regs->regs[rn];
	addr = untagged_addr(base);
	ptr = (void __user *)addr;
	if (!access_ok(rcpc ? VERIFY_READ : VERIFY_WRITE, ptr, size)) {
		status = -EFAULT;
		goto fault;
	}
	if ((addr & (size - 1)) || (rn == 31 && (base & 15))) {
		siginfo_t info = {
			.si_signo = SIGBUS, .si_code = BUS_ADRALN,
			.si_addr = ptr,
		};
		force_sig_info(SIGBUS, &info, current);
		return 0;
	}
	ptr = __uaccess_mask_ptr(ptr);

	/* EL1 loads can otherwise read execute-only mappings on some CPUs.
	 * Keep mprotect/munmap from racing the permission check and exclude
	 * device/PFN mappings: these are not ordinary atomic userspace RAM.
	 */
	required = rcpc ? VM_READ : (VM_READ | VM_WRITE);
	down_read(&mm->mmap_sem);
	for (attempt = 0; attempt < 2; ++attempt) {
		vma = find_vma(mm, addr);
		if (!vma || addr < vma->vm_start ||
		    size > vma->vm_end - addr ||
		    (vma->vm_flags & required) != required ||
		    (vma->vm_flags & (VM_IO | VM_PFNMAP | VM_MIXEDMAP))) {
			status = -EFAULT;
			break;
		}
		status = 0;
		pagefault_disable();
		/* No interrupt or migration may split an exclusive pair. */
		local_irq_save(irqflags);
		for (retry = 0; retry < 8; ++retry) {
			if (rcpc) {
				switch (size) {
				case 1: RCPC_LOAD("w", "b"); break;
				case 2: RCPC_LOAD("w", "h"); break;
				case 4: RCPC_LOAD("w", ""); break;
				case 8: RCPC_LOAD("x", ""); break;
				}
			} else {
				switch (size) {
				case 1: LSE_DISPATCH("w", "b"); break;
				case 2: LSE_DISPATCH("w", "h"); break;
				case 4: LSE_DISPATCH("w", ""); break;
				case 8: LSE_DISPATCH("x", ""); break;
				}
			}
			if (status <= 0)
				break;
		}
		local_irq_restore(irqflags);
		pagefault_enable();
		if (status != -EFAULT || attempt != 0)
			break;
		/* As in the 4.9 futex fault-in path, mmap_sem stays held. */
		status = fixup_user_fault(current, mm, addr,
					 rcpc ? 0 : FAULT_FLAG_WRITE, NULL);
		if (status)
			break;
	}
	up_read(&mm->mmap_sem);
	if (status == -EINVAL)
		return 1;
	if (status < 0)
		goto fault;
	if (status)
		return 0; /* no register/PC change on failed exclusive store */
	if (dst != 31)
		regs->regs[dst] = old & mask;
	if (trace_secilc) {
		trace_bit = (rcpc ? 17 : op) * 4 + (insn >> 30);
		if (!test_and_set_bit(trace_bit, secilc_seen))
			pr_info("A20S ISA secilc: completed opcode=%08x size=%u pc=%016lx\n",
				insn, size, (unsigned long)regs->pc);
	}
	regs->pc += 4;
	user_fastforward_single_step(current);
	return 0;
fault:
	if (trace_secilc || is_global_init(current))
		pr_warn_ratelimited("A20S ISA fault: %s[%d] opcode=%08x addr=%016lx status=%d\n",
			current->comm, task_pid_nr(current), insn, addr, status);
	arm64_notify_segfault(regs, addr);
	return 0;
}

#define ISA_HOOK(mask, value) { .instr_mask = (mask), .instr_val = (value), \
	.pstate_mask = PSR_MODE_MASK | PSR_MODE32_BIT, \
	.pstate_val = PSR_MODE_EL0t, .fn = isa_emu_handler }

static struct undef_hook isa_hooks[] = {
	ISA_HOOK(RMW_MASK, RMW_VAL),
	ISA_HOOK(CAS_MASK, CAS_VAL),
	ISA_HOOK(RCPC_MASK, RCPC_VAL),
};
static bool isa_enabled = true;
static int __init isa_setup(char *arg)
{
	return arg ? kstrtobool(arg, &isa_enabled) : -EINVAL;
}
early_param("a20s.isa", isa_setup);

static int __init isa_init(void)
{
	unsigned int i;

	if (!isa_enabled)
		return 0;
	for (i = 0; i < ARRAY_SIZE(isa_hooks); ++i)
		register_undef_hook(&isa_hooks[i]);
	pr_info("ARM64: experimental EL0 scalar LSE/RCpc translation enabled\n");
	return 0;
}
late_initcall(isa_init);
