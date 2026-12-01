# fs-verity staging status

Imported 13 complete donor files byte-for-byte from
https://github.com/xbill9/android_kernel_google_msm-4.9/commit/4afba48fce54a7e9da314622608f711addaba974
(upstream Linux 5.4 fs-verity, 4.9 adaptations; original SPDX and copyright retained).
The donor's replacement patch assumes an older fs-verity prototype already
exists in F2FS and VFS. The A20s tree does not contain that prerequisite.
Consequently this import is **not wired into Kconfig or Makefile**, cannot be
enabled, and must not be described as working fs-verity. No false-success
ioctls, filesystem feature flags or verification bypasses are provided.

Required before activation:
- VFS inode/superblock state, initialization, cleanup and inode flags are now staged. They remain inactive because the core is not selectable or linked; review lifetime and ABI when enabling.
- F2FS on-disk flags, xattrs, open/setattr and write protection, full read
  verification including holes/cache, decrypt then verify, metadata-page
  read/write and cleanup. Review all alternative read/write/mmap/GC paths.
- EXT4 support is separate; the donor only wires F2FS. Do not assume EXT4
  support merely because the core Kconfig help mentions it.
- Build, validate on disposable filesystem images with fsverity-utils
  (enable, measure, reject mutation, encrypted reads, corrupted data, remount,
  interrupted enable and rollback), and confirm data safety before device use.

BPF LRU follow-ups: df6210c1f2e4bf59cbfd2056963d19ec0edfdc43,
2b464695f6f1e4db3966a5a14f714955fbe03dcf,
57172ab81f3b46ebca83b2eeed4e73305b9fcd65,
9e60cf1a0e417f7402e0a57745b4310d2eda938f, and
bd8a0085ec596363460e0fa18c9829f9a09117a6 (adapted WRITE_ONCE in the
older unconditional set-ref path). Larger BPF ABI, verifier, BTF,
ring buffer, socket storage, map freeze and BPF/cgroup lifetime series
remain unported. No claim of current Android compatibility.

## Subsequent compatibility review
Restored the pre-existing BPF hash-map read/write access flags that the older LRU patch accidentally excluded. No BPF ID or map-freeze interfaces were added: their donor series requires the missing program test-run, program tags and object lifetime prerequisites. Do not add only the UAPI constants.

## F2FS integration follow-up

The core and F2FS backend are now wired through Kconfig, Kbuild, inode state, descriptor xattrs, enable/measure ioctls, post-decryption verification, holes and metadata reads, and buffered-write restrictions. CONFIG_FS_VERITY is deliberately not enabled in the shipping GSI config. For an isolated test build, enable FS_VERITY, F2FS_FS and F2FS_FS_XATTR and run olddefconfig. Do not flash onto important data before enable/measure, tamper rejection, encrypted I/O, GC, recovery, and fault-injection tests pass. EXT4 integration is not included. Earlier staging-only status above is superseded by this integration, not by a runtime certification.
