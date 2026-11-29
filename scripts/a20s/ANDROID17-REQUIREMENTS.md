# Android 17 legacy kernel audit (SM-A207M/F)

This is a boot-oriented legacy adaptation, not Android 17 CDD/GKI compliance. Keep Linux 4.9.227 reported accurately and retain the original A20s hardware tree and KernelSU. CPU OC stays disabled by default.

## Implemented in this change
- Real cpuset v2 semantics in v1 hierarchies, mount option and mount reporting. Adapted from Waiman Long's upstream e1cba4b85daa / b8d1b8ee93df, including bind-cache and hotplug-lock fixes e06b678e3b4e / b8eb5fd5bdb4. Vendor cpus_requested handling retained; task attach uses effective mask in v2 mode.
- Correct wipe-on-fork anon_vma lifetime per upstream 93949bb21b52; actual child zeroing retained.
- SELinux modern netlink xperm encoding recognized for legacy policies without netlink_xperm capability, adapted from xbill9 bf173c3ec796. Legacy nlmsg permissions remain authoritative; this does NOT implement netlink xperm enforcement. Policies requesting that capability are rejected for those rules. Legacy Android M decoding remains unchanged.
- PR_CAPBSET_READ returns absent (0) for unsupported capabilities 38..40 for native zygote. This is a deliberately narrow compatibility deviation, not a capability implementation; cap_valid, capset, drop, and authorization remain unchanged. No capabilities granted.

## Remaining kernel subsystem work
| Requirement | Existing evidence / missing work |
| --- | --- |
| eBPF 5.10+ features | Existing 4.9 BPF and cgroup programs; need real verifier, map types, ringbuf, sk_storage, BTF, object info, attach/link, helpers, networking integration and lifetime fixes. Header additions alone are insufficient. |
| Modern fscrypt | Existing v1 fscrypt; absent FS_IOC_ADD_ENCRYPTION_KEY. Need complete key management, ext4/f2fs integration and filesystem encryption validation, not an ioctl success stub. |
| DMA-BUF heaps | Legacy ION; full heap ABI plus vendor/gralloc compatibility needed. |
| Binder modern extensions | Inventory in kernel-capabilities.json; need implementation and ABI tests for missing ioctls. |
| SELinux modern policy | Only legacy netlink parsing; full netlink xperm, other policy capabilities and version support not present. |
| EROFS and newer file systems | Need actual source and filesystem validation; ext4 GSI remains preferable for testing. |
| Platform version gates / HALs | Cannot be satisfied by kernel backports alone; Android 17 bpfloader/netd, vold/init, zygote, VINTF and vendor policy may still require userspace modifications. |

Sources: https://dev.to/gde/android-16-on-a-49-kernel-lineageos-232-on-the-pixel-3a-5e79 ; https://dev.to/gde/android-17-on-a-49-kernel-lineageos-240-on-the-pixel-3a-1mok ; https://source.android.com/docs/compatibility/17/android-17-cdd ; https://source.android.com/docs/core/architecture/kernel/android-common . Other devices' results are not A20s boot evidence.

Runtime verification: baseline with OC disabled, capture dmesg/logcat/pstore, confirm sys.boot_completed, test cpuset mount in isolated namespace (do not remount active Android hierarchy), test-wipeonfork.c, networking, encryption, calls and camera. Never format data just to exercise a new encryption implementation. Build success does not prove boot success.

## Follow-up syscall backport
- `epoll_pwait2` (441) for native ARM64 and ARM32 compat, using fixed-width seconds/nanoseconds and the existing high-resolution wait path. Existing epoll_wait/pwait millisecond callers retained, invalid timeout rejected, NULL waits indefinitely. Adaptation of Linux 5.11 epoll work (58169a52ebc9a733aeb5bea857bc5daa71a301bb), runtime not tested.
- A closer candidate for remaining large migrations: https://github.com/anton-scholten/lineageos-galaxy-tab-s5e documents a 4.9 Samsung Qualcomm port using ~2450 ExyHyperBrick eBPF patches and EROFS. Port the generic commits with provenance and resolve conflicts instead of replacing A20s hardware code; still requires userspace encryption work.

## close_range follow-up
Native and compat syscall 436 now implement inclusive closing, CLOEXEC and UNSHARE with the existing 4.9 dup_fd ABI. The file table is locked while selecting/removing entries, and file release happens outside the spinlock. No modern fdtable signature replacement. Build and device tests pending.

## EROFS source import
Full 4.9-adapted EROFS driver and tracepoints imported from https://github.com/anton-scholten/android_kernel_samsung_sdm670/commit/230ccf8e8e63fd4bf58a2d4d0f28fff16af7a4b8 (ExyHyperBrick series with Tab S5e compatibility fixes). Original license notices and file contents retained; minimal atomic helpers and local build wiring added. Enables LZ4, xattrs, ACLs and security labels; max compressed cluster 64 pages. Newer incompatible EROFS features may still be rejected. A20s compile and mount tests not yet verified.

## Full donor integration (experimental)
Pinned SDM670 donor base `a30605a54f3b92627d868f169c72ef9c6ef82123` and Android 17 tip `4d88c14d44e2fce7fb1659721ef346f6344e453a` (2,484 commits ahead across 23.2 and 24.0). `import-android17-backports.sh` generates a source-authored generic patch with exact pins and author list, uses a synthetic common-base three-way merge, retains A20s device hardware, and publishes only an isolated review branch through Actions. It logs excluded paths and conflicts and restores conflicting paths to original A20s source for the review checkpoint. It does not certify or publish a flashable kernel from an unresolved merge. Review all omissions, especially toolchain, scheduler config, Binder, fscrypt, DRM, BPF networking and device-specific changes before compiling. The donor's own Android 17 port uses userspace shims and is not proof of SM-A207M boot. Do not flash the review branch.

## Review branch subsystem integration
BPF core and Binder donor files and FUSE-BPF conflict files are now staged; uclamp and modern userfaultfd enabled in GSI config. ION-backed DMA heap compatibility exposes system and system-uncached allocation nodes using real ION DMA buffers (no secure heaps; O_RDWR required). Keep vendor ION and SELinux/ueventd policy intact. This is not the complete generic kernel DMA-heap registration API. Neither source integration nor hardware runtime tests are certified. The CPU overclock option accepts a20s.oc=1843200 as an explicit alias for the existing 1.8432 GHz test cap; stock voltage/thermal protections remain. 1.8048 GHz is the stock maximum for matching speed bin 6; no safe above-stock maximum can be promised without device measurements.

## Review state after subsystem conflict resolution
- Initial donor integration run 46314283383 produced 593 changed files and 65 conflicts, then intentionally withheld release. This branch contains further explicit source resolutions across BPF, Binder, FUSE, cgroup, scheduler and memory APIs. Other original conflicts remain; a review build is a diagnostic, not certification.
- Full BPF core donor imports include syscall, verifier, core, cgroup and stackmap and matching headers. Network/TCP and some other integration conflicts remain. BPF features are not verified by header tokens.
- FUSE-BPF source integration preserves Samsung STLOG and freezer helpers; uclamp config replaces schedtune on this experimental profile, which might need vendor power HAL adjustments. Modern userfaultfd source and fork/shmem paths are staged; actual minor faults need testing.
- Binder freeze and spam-detection code is staged with legacy Samsung PID ioctl retained. Runtime not tested.
- ION-backed DMA heap allocation bridge provides system/system-uncached only. It intentionally does not implement protected heaps or generic kernel heap registration; device node SELinux/ueventd and cache coherency must be validated.
- Modern fscrypt v2 source was found at https://github.com/ExyHyperBrick/android_kernel_samsung_exynos9810/tree/401189fdfc65359ded5f1271e89974e22643222b/fs/crypto . Its ext4/f2fs and VFS APIs, superblock key lifetime and Exynos inline-crypto integration differ from this A20s Qualcomm PFK tree. Not imported into the active encryption path; do not use a success-only key ioctl shim or reformat existing encrypted data.
- Normal cooling: explicit 1843.2 MHz trial cap only, stock voltage and thermal protections, default stock. Maximum safe above-stock value is not established. No physical DDR overclock.

## Dedicated fscrypt-v2 experimental port
The complete donor fscrypt software core (policy v1/v2, HKDF, keyring, key setup, page and filename crypto, real key removal/status) is imported from ExyHyperBrick/android_kernel_samsung_exynos9810@401189fdfc65359ded5f1271e89974e22643222b. VFS superblock keyring ownership and teardown are wired. The companion workflow imports matching ext4/F2FS source and traces to an isolated source-review branch, then compiles. The existing A20s Qualcomm PFK/ICE configuration is deliberately not changed on main or the prior Android 17 review branch. Software-only test profile is not compatible by assumption with existing hardware-encrypted userdata. Do not flash this branch or use existing /data. No fscrypt runtime validation or release is claimed. Actual hardware-wrapped key integration and vendor policy remain unresolved.

## Consolidated main
All three review branches (including the Actions-created complete ext4/F2FS source snapshot) are incorporated via merge parent 4850ec5f9b20d807386b4e57b0f1dcacc440158b. Main remains experimental; prior source merge had unresolved conflicts and none of the integrated kernels have completed device testing. This profile disables Qualcomm PFK/ICE and must NOT be flashed over existing hardware-encrypted userdata. Latest upstream KernelSU-Next Legacy is pinned at e5f5ec998de88b9fc43c62cff8f7ae12d3f4800a, with version derived from full git history using upstream formula. Build entry point executable bit restored. Compile-only prerelease policy; no automatic flashable installer until validated. Branch cleanup checks ancestry and exact reviewed tips before removing branches.

## Code audit: post-consolidation
- Fixed the recursive kernel fscrypt UAPI include exposed by asm-offsets compilation. Kernel consumers now explicitly include the UAPI header; installed userspace headers retain the normal include path.
- Removed the duplicate close_range implementation with obsolete dup_fd(int *error) calling convention and duplicate fdtable declaration; retained the donor implementation and matching fd_range ABI.
- Reject NULL ION DMA-buffer exports before fd installation.
- The networking donor replaces Samsung Knox NPA sockopt IDs 55/56/58 with standard Linux meanings. Legacy vendor compatibility is unresolved; test with the actual vendor and do not claim all stock HALs work. Hardware-encrypted userdata is not supported by this experimental profile. No hardware or full eBPF functionality certification.

## Follow-up compiler diagnostics
Restored Samsung's original reserved-memory accounting declarations from the known buildable A20s commit, matching existing mm/memblock.c definitions. Guarded the architecture kprobe_fault_handler declaration when only uprobes are enabled; the generic disabled-kprobes stub remains authoritative. No change to manual KernelSU hook mode.

## Runtime source audit
- cpuset: intersect saved task affinity with the destination effective/online mask before attempting restoration; preserve original requested mask. Prevents selecting CPUs outside parent cpuset on hierarchy change or hotplug.
- Binder: wake freeze_wait when thread teardown drains the final outstanding transaction; READ_ONCE in wait predicate. The legacy Samsung PID ioctl copies into a local variable first to avoid partially changing the global on a failed copy_from_user. Multi-context freeze atomicity and privilege checks still need platform validation.
- fscrypt: reject unsupported wrapped-key requests explicitly (EOPNOTSUPP) and unknown flag bits (EINVAL). Existing ICE/PFK encrypted data is NOT supported, and software v2 policy must be exercised on a disposable test filesystem only.
- DMA heap: source audit checked ref handoff from ION handle to dma_buf and fd error cleanup; device cache-coherency and vendor permissions untested.
- EROFS, BPF, FUSE, scheduler, Binder, encryption and thermal behaviour are not device-certified. No hardware runtime measurements performed. See RUNTIME-AUDIT.md and runtime-smoke.sh.

## Syntax audit pass
The fork/futex/HugeTLB declarations were repaired in the preceding commit. The ext4 and F2FS donor guarded software key ioctls with the inline-hardware-crypto option, which the A20s profile deliberately disables. Guards now use FS_ENCRYPTION instead, including compat dispatch. CI checks shell/Python syntax and selected source invariants before compiling, and uses make -k to collect independent compiler failures in one run. A grouped diagnostics artifact is uploaded even on failed builds. These checks are not an exhaustive C syntax proof; the full ARM64 build must succeed.
