# BPF map-freeze backport
Based on upstream map-freeze commit bc8bfdf0c8de7738a86edaeb695a9d2cc0874dbd
in xbill9/android_kernel_google_msm-4.9. The A20s implementation preserves
command number 22 and uses a per-map mutex around syscall updates/deletes
and freeze to prevent a successful freeze racing an in-flight write.
Requires CAP_SYS_ADMIN and a writable map fd. Reads remain allowed.
This is syscall-side freeze, not BPF program-side read-only support.
Commands 10 through 21 remain unsupported; no unrelated ABI numbering
is changed.

Compile the smoke test with an Android NDK ARM64 compiler, then run the
result as a privileged user on the booted target. A host syntax check is
not a runtime test. The smoke test checks ordinary and LRU hash maps.
Full BTF, modern verifier, object IDs, program query, ring buffers and
socket storage are separate dependency chains and remain unported.
