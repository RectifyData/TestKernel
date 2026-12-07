# Manual build and checkpoint policy

The full build is workflow_dispatch only. No push trigger.
Use Actions > A20s kernel > Run workflow, selecting a20s-modern-backports.
A staging run does not produce an AnyKernel3 installer or publish a release.
Do not flash the raw build artifacts. Main and the prior releases are unchanged.

Before further changes, preserve the current branch SHA with a named checkpoint.
Known checkpoint refs:
- checkpoint/2026-12-01-pre-backports (6f9f254)
- checkpoint/2026-12-01-integration-c5d0d31
- checkpoint/2026-12-01-before-manual-audit (66bc591)

Audit repairs:
- Modern LZ4 partial decoder is private to EROFS, preserving legacy LZ4.
- Convert exact decoded byte count to filesystem success (zero); reject
  short reads and unknown algorithms, and avoid dumping output to dmesg.
- Reject invalid lengths before invoking the decoder.
- Guard one page-vector index path outside the debug-only assertion.
- Compile-check BPF smoke test and verify the new decoder symbol.
- Keep source/config and ABI checks distinct from hardware validation.

Remaining: full modern BPF and F2FS/fs-verity integration; actual EROFS
filesystem tests (compressed, uncompressed, malformed and memory pressure);
BPF syscall runtime tests and cpuset behavior tests. A compile success
alone does not establish Android 17 compatibility.
