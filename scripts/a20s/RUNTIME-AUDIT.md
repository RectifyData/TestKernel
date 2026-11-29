# A20s Android 17 runtime validation

**Source audit only. Do not flash this build onto existing encrypted userdata.**
Full kernel build has not succeeded at the time of this audit. No physical test
device is connected to CI. The donor and original A20s sources remain mixed.

| Area | Runtime finding / remaining gate |
|---|---|
| cpuset | Saved affinity must not escape the effective CPU mask; fixed. Test nested cpusets, hotplug and affinity restoration. |
| Binder | Thread teardown now wakes a waiter after the final transaction drains. Partial usercopy cannot overwrite the global Samsung PID. Test async flood, thread death, freeze/unfreeze across binder contexts. Review privilege and partial-freeze handling. |
| fscrypt | Wrapped keys explicitly rejected rather than treated as raw bytes. Test v1/v2 policy, key removal, remount, no-key access on disposable filesystem. ICE/PFK and hardware-wrapped keys remain unsupported. |
| DMA heaps | ION export owns a DMA buffer reference after handle release; check buffer survives closing heap fd, mmap, CPU sync, fd release and vendor GPU/camera import. |
| EROFS | Mount real GSI and APEX images read-only; verify compression feature compatibility. |
| eBPF | Test real map/program creation and attachment, then Android bpfloader, netd, accounting and Wi-Fi/mobile networking. Headers alone are not a pass. |
| FUSE-BPF | Test scoped storage, rename/unlink, backing inode lifetime, concurrent reads and daemon teardown. |
| SELinux | Netlink extended-permission policy capability is not implemented; a policy requiring it must fail rather than be treated as enforced. Bring-up permissive is not production security. |
| CPU OC | Stock default; test stock first. No confirmed safe above-stock frequency. No RAM OC. |

## Read-only device collection
Run `adb shell sh /data/local/tmp/runtime-smoke.sh` after pushing the script.
It does not change frequencies, partitions, encryption, policy, or files on
the device. Missing commands or inaccessible nodes are reported, not treated
as proof of missing features. Save output and compare stock kernel baseline.
This is an observation script, not an exhaustive functional test.

## Required release gates
1. Full linked ARM64 build and exact KernelSU version.
2. Successful Android boot and repeated reboot/suspend/resume on SM-A207M/F.
3. Storage read/write and disposable fscrypt policy tests; never test against
   the only copy of encrypted userdata.
4. Binder, BPF, FUSE, DMA, cpuset and vendor HAL regression tests.
5. Stock-frequency stability and enforcing SELinux with matching policy.
