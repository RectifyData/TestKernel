# A20s modern backport staging

Base: 6f9f2549549c12c47acebce2a42d2185a3de5139.
Integration branch: a20s-modern-backports; do not treat as a validated release.

## Donor snapshot and decisions
- xbill9/android_kernel_google_msm-4.9 @ a246c8fde224e3dfe55249100204254fba34fb2f: EROFS from 5.4.302 imported from 0efd82d0b976ae07117028048232d362efe003ed, verified by 21 matching Git blob IDs. GSI config enables LZ4, xattrs, ACL and security labels. No claim for big pclusters, fragments, ztailpacking or newer codecs.
- Same donor: four Binder fixes applied with unique exact-context hunks. Original commit messages and trailers retained below.
- Andrey0800770/samsung_sdm845-kernel @ 0af06306456547124a503ccbf5947db1bedcbdff: candidate Samsung Binder and newer EROFS fixes. Do not overlay incompatible driver versions.
- duhansysl/exynos9810-kernel @ 47c4430e1b2fb0b02ca34626135e66148d14cdf6: candidate BPF verifier/map/cgroup dependency chain; no isolated header-only changes.
- Renzprjkt/EROFS_4.9 @ 1f53a8e118218e1d5b2e4fc7ca9cfa830b4b4270: standalone newer EROFS reference; lacks trace header in its import and needs dependency validation. Use tested Pixel donor baseline first.

## Blockers
Binder freeze ae3d7d033aa4e3851116a169d2ba4bbe0b9b80cd fails exact context around transaction teardown; GET_FROZEN_INFO, freeze race and oneway spam changes depend on it or other missing changes. Do not apply individual UAPI constants without driver implementation.
BPF, fs-verity and modern cgroups require ordered source/dependency backports. Android 17 donor also uses userspace changes; GSI boot is not established.
No physical device boot yet. Full local builds of both configuration profiles are verified; see BUILD-VALIDATION.md.

## Binder provenance
```text
UPSTREAM: binder: use EINTR for interrupted wait for work

when interrupted by a signal, binder_wait_for_work currently returns
-ERESTARTSYS. This error code isn't propagated to user space, but a way
to handle interruption due to signals must be provided to code using
this API.

Replace this instance of -ERESTARTSYS with -EINTR, which is propagated
to user space.

binder_wait_for_work

Signed-off-by: Marco Ballesio <balejs@google.com>
Signed-off-by: Li Li <dualli@google.com>
Test: built, booted, interrupted a worker thread within
Acked-by: Todd Kjos <tkjos@google.com>
Link: https://lore.kernel.org/r/20210316011630.1121213-3-dualli@chromium.org
Signed-off-by: Greg Kroah-Hartman <gregkh@linuxfoundation.org>

(cherry picked from commit 95c16f9d9cf9db090ae16179f1f721284a6f3aef)
[ Found from a captured crash on 24.0-20261127, kernel 4.9.337-ga0f3ef14d1cb (yogagpu, 2026-11-27 22:08):
  libbinder logged "Driver returned error (-512 (Unknown error 512))" from BINDER_WRITE_READ
  after the driver had consumed a BC_TRANSACTION. libbinder keeps a command it was not
  told was consumed, the error callback made the next call, the stale command went
  first, the driver refused it ("got new transaction with bad transaction stack") and
  com.google.android.gms.unstable aborted: "Driver did not consume write buffer. err: OK
  consumed: 68 of 136". 44 such tombstones on three phones on 2026-11-27, the oldest
  from 2026-11-23 (the tombstone directory keeps the last 50). ]

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Donor-commit: 2bb01e999a332b9976c374ea07a89a5972418f95
```

```text
UPSTREAM: binder: fix hang of unregistered readers

With the introduction of binder_available_for_proc_work_ilocked() in
commit 1b77e9dcc3da ("ANDROID: binder: remove proc waitqueue") a binder
thread can only "wait_for_proc_work" after its thread->looper has been
marked as BINDER_LOOPER_STATE_{ENTERED|REGISTERED}.

This means an unregistered reader risks waiting indefinitely for work
since it never gets added to the proc->waiting_threads. If there are no
further references to its waitqueue either the task will hang. The same
applies to readers using the (e)poll interface.

I couldn't find the rationale behind this restriction. So this patch
restores the previous behavior of allowing unregistered threads to
"wait_for_proc_work". Note that an error message for this scenario,
which had previously become unreachable, is now re-enabled.

Fixes: 1b77e9dcc3da ("ANDROID: binder: remove proc waitqueue")
Cc: stable@vger.kernel.org
Cc: Martijn Coenen <maco@google.com>
Cc: Arve Hjønnevåg <arve@google.com>
Signed-off-by: Carlos Llamas <cmllamas@google.com>
Link: https://lore.kernel.org/r/20240711201452.2017543-1-cmllamas@google.com
Signed-off-by: Greg Kroah-Hartman <gregkh@linuxfoundation.org>

(cherry picked from commit 31643d84b8c3d9c846aa0e20bc033e46c68c7e7d)
Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Donor-commit: 1bae9874f73c8da6302d59d107c2ddd6a1bc2224
```

```text
UPSTREAM: binder: remove "invalid inc weak" check

There are no scenarios where a weak increment is invalid on binder_node.
The only possible case where it could be invalid is if the kernel
delivers BR_DECREFS to the process that owns the node, and then
increments the weak refcount again, effectively "reviving" a dead node.

However, that is not possible: when the BR_DECREFS command is delivered,
the kernel removes and frees the binder_node. The fact that you were
able to call binder_inc_node_nilocked() implies that the node is not yet
destroyed, which implies that BR_DECREFS has not been delivered to
userspace, so incrementing the weak refcount is valid.

Note that it's currently possible to trigger this condition if the owner
calls BINDER_THREAD_EXIT while node->has_weak_ref is true. This causes
BC_INCREFS on binder_ref instances to fail when they should not.

Cc: stable@vger.kernel.org
Fixes: 457b9a6f09f0 ("Staging: android: add binder driver")
Reported-by: Yu-Ting Tseng <yutingtseng@google.com>
Signed-off-by: Alice Ryhl <aliceryhl@google.com>
Link: https://patch.msgid.link/20251015-binder-weak-inc-v1-1-7914b092c371@google.com
Signed-off-by: Greg Kroah-Hartman <gregkh@linuxfoundation.org>
(cherry picked from commit d90eeb8ecd227c204ab6c34a17b372bd950b7aa2)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Donor-commit: a488aa1016bb3cdfae2db604a23994760fc06cff
```

```text
UPSTREAM: binder: fix incorrect cmd to binder_stat_br

commit 26549d177410 ("binder: guarantee txn complete / errors delivered
in-order") passed the locally declared and undefined cmd
to binder_stat_br() which results in a bogus cmd field in a trace
event and BR stats are incremented incorrectly.

Change to use e->cmd which has been initialized.

Signed-off-by: Todd Kjos <tkjos@google.com>
Reported-by: Dan Carpenter <dan.carpenter@oracle.com>
Fixes: 26549d177410 ("binder: guarantee txn complete / errors delivered in-order")
Signed-off-by: Greg Kroah-Hartman <gregkh@linuxfoundation.org>
(cherry picked from commit 4f9adc8f91ba996374cd9487ecd1180fa99b9438)
Signed-off-by: Greg Kroah-Hartman <gregkh@google.com>
Change-Id: I3bdef308dcc4453c0c538c1be414801d18d49aa5
Signed-off-by: Greg Kroah-Hartman <gregkh@google.com>
Donor-commit: 6f9b0092dc22c61f09c6e2258b46c64432ecf176
```

## 5.10 feature port (branch arena/7b6724eb-testkernel)

Ported onto this 4.9.227 tree, in dependency order. All of it builds in the
local verification profiles described in BUILD-VALIDATION.md.

- BPF: 5.10 UAPI (`include/uapi/linux/bpf.h`, `btf.h`), map types through
  `BPF_MAP_TYPE_INODE_STORAGE`, prog types through `BPF_PROG_TYPE_SK_LOOKUP`,
  helpers 0-155, JMP32, atomics, ringbuf, map-in-map, LPM trie, queue/stack,
  reuseport array, cpumap/devmap, XSKMAP, local storage, offload stub.
- BPF_EVENTS: `bpf_trace_run1..20`, raw tracepoint attach, kprobe/uprobe
  BPF, `PERF_EVENT_IOC_QUERY_BPF`, 20-argument `BPF_COUNT_ARGS`.
- BPF_PROG_TEST_RUN for skb, XDP and flow dissector (`net/bpf/test_run.c`).
- BPF networking: cgroup sock/sock_addr/sockopt hooks for IPv4 and IPv6,
  `BPF_SOCK_OPS`, reuseport BPF, sk_msg/sockmap, lwt_bpf, bpf_sk_storage.
- XDP: `net/core/xdp.c` helpers, AF_XDP in copy mode (`net/xdp/`).
- 5.10 userspace-visible version spoof: `CONFIG_A20S_ANDROID_510_UTS_COMPAT`
  (release string `5.10.198-a20s-compat`; the real kernel stays 4.9.227).
- membarrier: `MEMBARRIER_CMD_GLOBAL`, `GLOBAL_EXPEDITED`,
  `REGISTER_GLOBAL_EXPEDITED`, `PRIVATE_EXPEDITED`,
  `REGISTER_PRIVATE_EXPEDITED` with the v5.10 scheduler hooks
  (`mm->membarrier_state`, `rq->membarrier_state`, `membarrier_switch_mm()`,
  `membarrier_exec_mmap()`). The SYNC_CORE commands are accepted in the UAPI
  and return -EINVAL, as upstream does on architectures without
  `CONFIG_ARCH_HAS_MEMBARRIER_SYNC_CORE`. The RSEQ commands (5.10) need
  `CONFIG_RSEQ`, which 4.9 does not have, and are not advertised.
- TCP ULP framework: `struct tcp_ulp_ops`, `TCP_ULP` socket option,
  `net/ipv4/tcp_ulp.c`, `inet_diag` `INET_DIAG_ULP_INFO`,
  `/proc/sys/net/ipv4/tcp_available_ulp`. The TLS module (`net/tls`) itself
  is not ported.
- strparser: v5.10 implementation (workqueue message timer, `strp_process()`,
  no-socket mode, lock/unlock callbacks); KCM and the BPF stream parser were
  updated to the renamed fields. `alloc_skb_for_msg()` and
  `sock_owned_by_user_nocheck()` were added as 4.9 shims.

Not ported: BPF trampolines/dispatcher, struct_ops, iterators, netns_bpf,
prog-pack, XSK zero-copy and driver support, fsverity, TCP ULP modules.

## Bug scan

Whole-tree scan with GCC 4.9 (`-Wsizeof-pointer-memaccess -Wlogical-op` over
every object of the defconfig build), plus scripted audits for
`sizeof(pointer)` allocations, `memcpy`/`memset` of `sizeof(pointer)`,
ignored `copy_from_user`/`copy_to_user` results and `sprintf` into fixed
buffers, plus `W=1` on every file changed by the port.

Fixed:
- `drivers/input/misc/abov_sar.c`, `abov_sar_single.c`: platform data was
  allocated with `sizeof(pointer)` (8 bytes for a 120-byte struct) and then
  written through; `abov_sar.c` also leaked the register array on the
  device-tree error path and did not check its allocation.
- `kernel/sched/tune.c`: the `sched_cfs_boost` write handler compared an
  unsigned value with -100, so every write returned -EINVAL.
- `drivers/char/diag/diagchar_core.c`: `diag_md_peripheral_switch()` used
  `||` where `&&` was meant, so it rejected every request, and it had no
  return value on the success path.
- `drivers/platform/msm/ipa/ipa_v2/ipa_qmi_service.c`: filter action range
  check could never be true.
- `drivers/usb/gadget/function/f_qdss.c`: debug interface enable accepted
  any value instead of 0 or 1.
- `drivers/misc/hardware_info.c`: bounded the board-info sysfs formatting.

Reported, not changed: seven always-true `if (ret || ret == 0)` conditions in
the ilitek manufacturing-test INI parser
(`drivers/input/touchscreen/ili9881h/ilitek_mp.c`); a fix changes which
default is used for a missing key, which needs vendor confirmation.
