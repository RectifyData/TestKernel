/* SPDX-License-Identifier: GPL-2.0 */
#ifndef _ASM_GENERIC_ERROR_INJECTION_H
#define _ASM_GENERIC_ERROR_INJECTION_H

#if defined(CONFIG_FUNCTION_ERROR_INJECTION) && defined(CONFIG_S390)
#define _ASM_EXTABLE_UA(insn, fixup)	_ASM_EXTABLE(insn, fixup)
#else
#define _ASM_EXTABLE_UA(insn, fixup)	_ASM_EXTABLE(insn, fixup)
#endif

struct error_injection_entry {
	unsigned long	addr;
	int		opcode;
};

#endif /* _ASM_GENERIC_ERROR_INJECTION_H */
