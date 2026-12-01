# BTF implementation and limitations

Imported and adapted the validated-type parser and object management from
xbill9/android_kernel_google_msm-4.9 @ a246c8fde224e3dfe55249100204254fba34fb2f
(kernel/bpf/btf.c, include/linux/btf.h, include/uapi/linux/btf.h).
Original authorship and license retained. The parser includes the donor's
type resolution, bounds checking and follow-up fixes through BTF_KIND_DATASEC.

The A20s implementation uses its existing allocation/RCU/IDR primitives and
an independent bounded verifier log. BPF_BTF_LOAD (18), BPF_BTF_GET_FD_BY_ID
(19), and BTF object info via command 15 are wired into the syscall.
Hash/array/LRU map creation can retain validated BTF metadata, with type
size checks and reference cleanup. Keyless array metadata is limited to
DATASEC. Map-value spin lock metadata is rejected because this kernel
does not implement BPF spin locks.

This is not full modern BTF: program function/line metadata, map/prog object
IDs and info, later BTF kinds (FLOAT, ENUM64, tags), CO-RE support and modern
verifier features are not provided. Build and runtime tests are outstanding.
