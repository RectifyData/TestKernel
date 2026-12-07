# BPF ring buffer backport

Source: https://github.com/xbill9/android_kernel_google_msm-4.9/commit/0fb294ce07cede0d119d5d861fa14ed6557eeb50
Upstream Linux 5.10.272 ring buffer, Andrii Nakryiko and subsequent maintainers.

Implemented in this 4.9 tree: map type 27, privileged creation, memlock
precharge and charge, double-mapped payload pages, read-only producer/data
mappings, writable consumer position, poll, output helper 130 and query
helper 134. Copy output is restricted to a verified initialized stack
range (or zero-length NULL); the original verifier does not support
reference-tracked allocated pointers. No reserve/submit/discard helpers,
NUMA map flags or BTF metadata are advertised. Ordinary element syscalls
and map freezing reject ring buffers. Existing map types keep their ABI.

Validation required: build, then test actual map creation and mapping,
read-only mapping and mprotect rejection, producer/consumer wraparound,
poll notification, helper output, and verifier rejection of invalid sizes
and pointers. A modern Android loader may require missing reserve/submit
or BTF; this is not full ring-buffer compatibility or boot certification.
