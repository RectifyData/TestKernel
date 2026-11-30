# A20s bootstrap linker ISA compatibility

The Snapdragon 450 uses Cortex-A53 (Armv8-A). MOPS, SVE, SVE2 and SME are not native CPU features on this SoC. Adding HWCAP bits or a no-op illegal-instruction handler does not implement them. Leave hardware detection intact.

Modern Bionic includes optional optimized implementations selected at runtime. Their presence in an ELF does not establish that they execute on an A53. For example, see https://android.googlesource.com/platform/bionic/+/main/libc/arch-arm64/dynamic_function_dispatch.cpp and https://www.kernel.org/doc/html/latest/arch/arm64/elf_hwcaps.html.

## Preflight

Extract the actual system image read-only. With Python 3.9+ and a modern LLVM objdump supporting MOPS, SVE2 and SME (LLVM 18 or newer recommended), run:

```sh
python3 scripts/a20s/check-linker-isa.py extracted/system/bin/bootstrap/linker64
```

Adjust the path for the image layout. Exit status 0 means no candidates were found, 1 means review required, 2 means the scan failed. Results are static disassembly candidates, not proof of reachable instructions. Feature labels may overlap (e.g. streaming SVE instructions). Unknown instructions outside the four extension groups also require review. If a boot crash occurs, collect the actual SIGILL instruction and module-relative PC from the tombstone; match against the disassembly. A compatible Bionic build and matching runtime/APEX components are required if the faulting path contains mandatory newer instructions. Do not replace only the linker with a binary from an unrelated Android version.

This tool does not emulate instructions, change kernel runtime behavior, modify an image, or certify Android 17 boot.
