/* SPDX-License-Identifier: GPL-2.0-only */
/* Run as a privileged user on the target kernel, not on the build host. */
#include <errno.h>
#include <linux/bpf.h>
#include <linux/btf.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <unistd.h>

static int bpf_call(enum bpf_cmd cmd, union bpf_attr *a)
{
    return syscall(__NR_bpf, cmd, a, sizeof(*a));
}

static int test(enum bpf_map_type type)
{
    union bpf_attr a = {0};
    uint32_t key = 7, value = 42, result = 0;
    int fd, duplicate = -1, by_id = -1, rc = 1;
    struct bpf_map_info info = {0};
    a.map_type = type;
    a.key_size = sizeof(key);
    a.value_size = sizeof(value);
    a.max_entries = 8;
    fd = bpf_call(BPF_MAP_CREATE, &a);
    if (fd < 0) { perror("map create"); return 1; }
    memset(&a, 0, sizeof(a));
    a.info.bpf_fd = fd;
    a.info.info_len = sizeof(info);
    a.info.info = (uintptr_t)&info;
    if (bpf_call(BPF_OBJ_GET_INFO_BY_FD, &a) || !info.id ||
        info.type != (uint32_t)type || info.max_entries != 8) {
        fprintf(stderr, "map metadata mismatch\n"); goto out;
    }
    memset(&a, 0, sizeof(a));
    a.map_id = info.id;
    by_id = bpf_call(BPF_MAP_GET_FD_BY_ID, &a);
    if (by_id < 0) { perror("map get by ID"); goto out; }
    memset(&a, 0, sizeof(a));
    a.start_id = info.id - 1;
    if (bpf_call(BPF_MAP_GET_NEXT_ID, &a) || a.next_id != info.id) {
        fprintf(stderr, "map ID enumeration mismatch\n"); goto out;
    }
    memset(&a, 0, sizeof(a));
    a.map_fd = fd;
    a.key = (uintptr_t)&key;
    a.value = (uintptr_t)&value;
    if (bpf_call(BPF_MAP_UPDATE_ELEM, &a)) { perror("initial update"); goto out; }
    duplicate = dup(fd);
    if (duplicate < 0) { perror("dup"); goto out; }
    memset(&a, 0, sizeof(a));
    a.map_fd = fd;
    if (bpf_call(BPF_MAP_FREEZE, &a)) { perror("freeze"); goto out; }
    if (bpf_call(BPF_MAP_FREEZE, &a) != -1 || errno != EBUSY) {
        fprintf(stderr, "repeated freeze did not return EBUSY\n"); goto out;
    }
    memset(&a, 0, sizeof(a));
    a.map_fd = duplicate;
    a.key = (uintptr_t)&key;
    a.value = (uintptr_t)&value;
    value = 99;
    if (bpf_call(BPF_MAP_UPDATE_ELEM, &a) != -1 || errno != EPERM) {
        fprintf(stderr, "frozen update was not denied\n"); goto out;
    }
    a.value = 0;
    if (bpf_call(BPF_MAP_DELETE_ELEM, &a) != -1 || errno != EPERM) {
        fprintf(stderr, "frozen delete was not denied\n"); goto out;
    }
    a.value = (uintptr_t)&result;
    if (bpf_call(BPF_MAP_LOOKUP_ELEM, &a) || result != 42) {
        fprintf(stderr, "frozen map lookup failed or value changed\n"); goto out;
    }
    printf("PASS map type %d: update, freeze, duplicate fd, rejection and lookup\n", type);
    rc = 0;
out:
    if (by_id >= 0) close(by_id);
    if (duplicate >= 0) close(duplicate);
    close(fd);
    return rc;
}

/* Exercise the exact plain ARRAY map shape used by Android 17 netd. */
/* Exercise the exact plain ARRAY map shape used by Android 17 netd. */
static int test_blocked_ports_array(void)
{
    union bpf_attr a = {0};
    struct bpf_map_info info = {0};
    uint32_t key = 1023;
    uint64_t value = 0x8000000000000001ULL;
    uint64_t result = 0;
    int fd, rc = 1;

    a.map_type = BPF_MAP_TYPE_ARRAY;
    a.key_size = sizeof(key);
    a.value_size = sizeof(value);
    a.max_entries = 1024;
    /* Android netd's blocked_ports_map is a normal, non-mmapable ARRAY. */
    memcpy(a.map_name, "blocked_ports_map", sizeof(a.map_name));

    fd = bpf_call(BPF_MAP_CREATE, &a);
    if (fd < 0) {
        perror("blocked_ports_map create");
        return 1;
    }

    memset(&a, 0, sizeof(a));
    a.info.bpf_fd = fd;
    a.info.info_len = sizeof(info);
    a.info.info = (uintptr_t)&info;
    if (bpf_call(BPF_OBJ_GET_INFO_BY_FD, &a) ||
        info.type != BPF_MAP_TYPE_ARRAY ||
        info.key_size != sizeof(key) ||
        info.value_size != sizeof(value) ||
        info.max_entries != 1024 ||
        info.map_flags != 0 ||
        memcmp(info.name, "blocked_ports_m", BPF_OBJ_NAME_LEN - 1) ||
        info.name[BPF_OBJ_NAME_LEN - 1] != '\0') {
        fprintf(stderr, "blocked_ports_map metadata or truncated name mismatch\n");
        goto out;
    }

    memset(&a, 0, sizeof(a));
    a.map_fd = fd;
    a.key = (uintptr_t)&key;
    a.value = (uintptr_t)&value;
    if (bpf_call(BPF_MAP_UPDATE_ELEM, &a)) {
        perror("blocked_ports_map update");
        goto out;
    }

    a.value = (uintptr_t)&result;
    if (bpf_call(BPF_MAP_LOOKUP_ELEM, &a) || result != value) {
        fprintf(stderr, "blocked_ports_map lookup mismatch: %#llx\n",
                (unsigned long long)result);
        goto out;
    }

    printf("PASS Android netd blocked_ports_map: ARRAY int/u64 x 1024, flags=0, 16-byte name truncation\n");
    rc = 0;
out:
    close(fd);
    return rc;
}

/* Load Android netd's real blocked-port lookup shape for IPv4 and IPv6 bind hooks. */
static int test_cgroup_sock_addr_bind_map(enum bpf_attach_type attach_type)
{
    static const char license[] = "GPL";
    char log[16384] = {0};
    union bpf_attr map = {0}, prog = {0};
    struct bpf_insn insns[] = {
        { .code = BPF_ALU64 | BPF_MOV | BPF_X,
          .dst_reg = BPF_REG_6, .src_reg = BPF_REG_1 },
        { .code = BPF_LDX | BPF_W | BPF_MEM,
          .dst_reg = BPF_REG_2, .src_reg = BPF_REG_6,
          .off = offsetof(struct bpf_sock_addr, user_port) },
        /* Keep the ARRAY key in range [0, 1023], as for a 16-bit port. */
        { .code = BPF_JMP | BPF_JGT | BPF_K,
          .dst_reg = BPF_REG_2, .imm = 65535, .off = 9 },
        { .code = BPF_ALU64 | BPF_RSH | BPF_K,
          .dst_reg = BPF_REG_2, .imm = 6 },
        { .code = BPF_STX | BPF_W | BPF_MEM,
          .dst_reg = BPF_REG_10, .src_reg = BPF_REG_2, .off = -4 },
        { .code = BPF_LD | BPF_DW | BPF_IMM,
          .dst_reg = BPF_REG_1, .src_reg = BPF_PSEUDO_MAP_FD },
        { .code = 0 },
        { .code = BPF_ALU64 | BPF_MOV | BPF_X,
          .dst_reg = BPF_REG_2, .src_reg = BPF_REG_10 },
        { .code = BPF_ALU64 | BPF_ADD | BPF_K,
          .dst_reg = BPF_REG_2, .imm = -4 },
        { .code = BPF_JMP | BPF_CALL, .imm = BPF_FUNC_map_lookup_elem },
        { .code = BPF_JMP | BPF_JEQ | BPF_K,
          .dst_reg = BPF_REG_0, .imm = 0, .off = 1 },
        { .code = BPF_LDX | BPF_DW | BPF_MEM,
          .dst_reg = BPF_REG_0, .src_reg = BPF_REG_0 },
        { .code = BPF_ALU64 | BPF_MOV | BPF_K,
          .dst_reg = BPF_REG_0, .imm = 1 },
        { .code = BPF_JMP | BPF_EXIT },
    };
    int map_fd, prog_fd;

    map.map_type = BPF_MAP_TYPE_ARRAY;
    map.key_size = sizeof(uint32_t);
    map.value_size = sizeof(uint64_t);
    map.max_entries = 1024;
    memcpy(map.map_name, "blocked_ports_map", sizeof(map.map_name));
    map_fd = bpf_call(BPF_MAP_CREATE, &map);
    if (map_fd < 0) {
        perror("bind BPF map create");
        return 1;
    }

    insns[5].imm = map_fd;
    prog.prog_type = BPF_PROG_TYPE_CGROUP_SOCK_ADDR;
    prog.expected_attach_type = attach_type;
    prog.insn_cnt = sizeof(insns) / sizeof(insns[0]);
    prog.insns = (uintptr_t)insns;
    prog.license = (uintptr_t)license;
    prog.log_buf = (uintptr_t)log;
    prog.log_size = sizeof(log);
    prog.log_level = 1;

    prog_fd = bpf_call(BPF_PROG_LOAD, &prog);
    if (prog_fd < 0) {
        fprintf(stderr,
                "CGROUP_SOCK_ADDR bind attach type %u failed: %s; verifier: %s\n",
                (unsigned int)attach_type, strerror(errno), log);
        close(map_fd);
        return 1;
    }

    close(prog_fd);
    close(map_fd);
    printf("PASS CGROUP_SOCK_ADDR bind attach type %u: user_port, ARRAY map_lookup_elem and u64 value access\n",
           (unsigned int)attach_type);
    return 0;
}

/* Exercise BPF_F_MMAPABLE independently of Android netd's map definition. */
static int test_mmapable_array(void)
{
    union bpf_attr a = {0};
    struct bpf_map_info info = {0};
    uint32_t key = 1023;
    uint64_t value = 0x8000000000000001ULL;
    uint64_t result = 0;
    uint64_t *mapped = MAP_FAILED;
    uint64_t *mapped_page = MAP_FAILED;
    void *out_of_range = MAP_FAILED;
    size_t page_size = (size_t)sysconf(_SC_PAGESIZE);
    size_t map_size = 1024 * sizeof(uint64_t);
    size_t mmap_size;
    int fd, rc = 1;

    if (!page_size || (page_size & (page_size - 1))) {
        fprintf(stderr, "invalid system page size\n");
        return 1;
    }
    mmap_size = (map_size + page_size - 1) & ~(page_size - 1);

    a.map_type = BPF_MAP_TYPE_ARRAY;
    a.key_size = sizeof(key);
    a.value_size = sizeof(value);
    a.max_entries = 1024;
    a.map_flags = BPF_F_MMAPABLE;
    memcpy(a.map_name, "mmap_smoke", sizeof("mmap_smoke"));

    fd = bpf_call(BPF_MAP_CREATE, &a);
    if (fd < 0) {
        perror("mmapable ARRAY create");
        return 1;
    }

    memset(&a, 0, sizeof(a));
    a.info.bpf_fd = fd;
    a.info.info_len = sizeof(info);
    a.info.info = (uintptr_t)&info;
    if (bpf_call(BPF_OBJ_GET_INFO_BY_FD, &a) ||
        info.type != BPF_MAP_TYPE_ARRAY ||
        info.key_size != sizeof(key) ||
        info.value_size != sizeof(value) ||
        info.max_entries != 1024 ||
        !(info.map_flags & BPF_F_MMAPABLE) ||
        strcmp(info.name, "mmap_smoke")) {
        fprintf(stderr, "mmapable ARRAY metadata mismatch\n");
        goto out;
    }

    mapped = mmap(NULL, mmap_size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (mapped == MAP_FAILED) {
        perror("mmapable ARRAY mmap");
        goto out;
    }

    /* Userspace -> kernel map visibility. */
    mapped[key] = value;
    memset(&a, 0, sizeof(a));
    a.map_fd = fd;
    a.key = (uintptr_t)&key;
    a.value = (uintptr_t)&result;
    if (bpf_call(BPF_MAP_LOOKUP_ELEM, &a) || result != value) {
        fprintf(stderr, "mmapable ARRAY userspace write not visible to lookup\n");
        goto out;
    }

    /* BPF syscall -> userspace mapping visibility. */
    value = 0x123456789abcdef0ULL;
    memset(&a, 0, sizeof(a));
    a.map_fd = fd;
    a.key = (uintptr_t)&key;
    a.value = (uintptr_t)&value;
    if (bpf_call(BPF_MAP_UPDATE_ELEM, &a)) {
        perror("mmapable ARRAY update");
        goto out;
    }
    if (mapped[key] != value) {
        fprintf(stderr, "mmapable ARRAY update not visible in userspace\n");
        goto out;
    }

    /*
     * A non-zero mmap file offset must select the corresponding value page.
     * This catches the historical bug where mmap ignored vm_pgoff.
     */
    if (mmap_size > page_size) {
        size_t page_entries = page_size / sizeof(*mapped);
        uint64_t offset_marker = 0xfedcba9876543210ULL;

        mapped[page_entries] = offset_marker;
        mapped_page = mmap(NULL, page_size, PROT_READ, MAP_SHARED, fd,
                           (off_t)page_size);
        if (mapped_page == MAP_FAILED) {
            perror("mmapable ARRAY partial mmap");
            goto out;
        }
        if (mapped_page[0] != offset_marker ||
            mapped_page[0] != mapped[page_entries]) {
            fprintf(stderr, "mmapable ARRAY partial mmap offset mismatch\n");
            goto out;
        }
        munmap(mapped_page, page_size);
        mapped_page = MAP_FAILED;
    }

    /* Mapping one page beyond the value area must fail cleanly. */
    errno = 0;
    out_of_range = mmap(NULL, page_size, PROT_READ | PROT_WRITE,
                        MAP_SHARED, fd, (off_t)mmap_size);
    if (out_of_range != MAP_FAILED) {
        munmap(out_of_range, page_size);
        out_of_range = MAP_FAILED;
        fprintf(stderr, "mmapable ARRAY accepted an out-of-range mmap\n");
        goto out;
    }
    if (errno != EINVAL) {
        perror("mmapable ARRAY out-of-range mmap");
        goto out;
    }

    puts("PASS BPF_F_MMAPABLE ARRAY: bidirectional visibility, page offsets and bounds");
    rc = 0;
out:
    if (mapped_page != MAP_FAILED)
        munmap(mapped_page, page_size);
    if (mapped != MAP_FAILED)
        munmap(mapped, mmap_size);
    close(fd);
    return rc;
}

/*
 * Verify socket-lookup helper dispatch for CGROUP_SKB without attaching a
 * program or generating traffic. The tuple is initialized on the BPF stack;
 * lookup results are NULL-checked and every acquired reference is released.
 */
static int test_cgroup_skb_socket_lookup_helper(enum bpf_func_id helper)
{
    static const char license[] = "GPL";
    char log[16384] = {0};
    struct bpf_insn insns[] = {
        { .code = BPF_ALU64 | BPF_MOV | BPF_X,
          .dst_reg = BPF_REG_6, .src_reg = BPF_REG_1 },
        { .code = BPF_ST | BPF_MEM | BPF_W,
          .dst_reg = BPF_REG_10, .off = -16, .imm = 0 },
        { .code = BPF_ST | BPF_MEM | BPF_W,
          .dst_reg = BPF_REG_10, .off = -12, .imm = 0 },
        { .code = BPF_ST | BPF_MEM | BPF_W,
          .dst_reg = BPF_REG_10, .off = -8, .imm = 0 },
        { .code = BPF_ALU64 | BPF_MOV | BPF_X,
          .dst_reg = BPF_REG_1, .src_reg = BPF_REG_6 },
        { .code = BPF_ALU64 | BPF_MOV | BPF_X,
          .dst_reg = BPF_REG_2, .src_reg = BPF_REG_10 },
        { .code = BPF_ALU64 | BPF_ADD | BPF_K,
          .dst_reg = BPF_REG_2, .imm = -16 },
        { .code = BPF_ALU64 | BPF_MOV | BPF_K,
          .dst_reg = BPF_REG_3, .imm = 12 },
        { .code = BPF_ALU64 | BPF_MOV | BPF_K,
          .dst_reg = BPF_REG_4, .imm = -1 },
        { .code = BPF_ALU64 | BPF_MOV | BPF_K,
          .dst_reg = BPF_REG_5, .imm = 0 },
        { .code = BPF_JMP | BPF_CALL, .imm = helper },
        { .code = BPF_JMP | BPF_JEQ | BPF_K,
          .dst_reg = BPF_REG_0, .imm = 0, .off = 2 },
        { .code = BPF_ALU64 | BPF_MOV | BPF_X,
          .dst_reg = BPF_REG_1, .src_reg = BPF_REG_0 },
        { .code = BPF_JMP | BPF_CALL, .imm = BPF_FUNC_sk_release },
        { .code = BPF_ALU64 | BPF_MOV | BPF_K,
          .dst_reg = BPF_REG_0, .imm = 1 },
        { .code = BPF_JMP | BPF_EXIT },
    };
    union bpf_attr a = {0};
    int fd;

    a.prog_type = BPF_PROG_TYPE_CGROUP_SKB;
    a.expected_attach_type = BPF_CGROUP_INET_EGRESS;
    a.insn_cnt = sizeof(insns) / sizeof(insns[0]);
    a.insns = (uintptr_t)insns;
    a.license = (uintptr_t)license;
    a.log_buf = (uintptr_t)log;
    a.log_size = sizeof(log);
    a.log_level = 1;

    fd = bpf_call(BPF_PROG_LOAD, &a);
    if (fd < 0) {
        fprintf(stderr,
                "CGROUP_SKB socket lookup helper %u failed: %s; verifier: %s\n",
                (unsigned int)helper, strerror(errno), log);
        return 1;
    }

    close(fd);
    printf("PASS CGROUP_SKB socket lookup helper %u and sk_release\n",
           (unsigned int)helper);
    return 0;
}

static size_t make_func_btf(uint8_t *buf, uint32_t linkage)
{
    static const char strings[] = "\0int\0uint64_t\0foo\0";
    struct btf_header hdr = {0};
    struct btf_type t = {0};
    uint32_t int_data;
    size_t off = sizeof(hdr);
    size_t type_bytes;

    memset(buf, 0, sizeof(hdr) + 56 + sizeof(strings) - 1);

    t.name_off = 1;
    t.info = BTF_KIND_INT << 24;
    t.size = sizeof(uint32_t);
    memcpy(buf + off, &t, sizeof(t));
    off += sizeof(t);
    int_data = (BTF_INT_SIGNED << 24) | 32;
    memcpy(buf + off, &int_data, sizeof(int_data));
    off += sizeof(int_data);

    memset(&t, 0, sizeof(t));
    t.name_off = 5;
    t.info = BTF_KIND_INT << 24;
    t.size = sizeof(uint64_t);
    memcpy(buf + off, &t, sizeof(t));
    off += sizeof(t);
    int_data = 64;
    memcpy(buf + off, &int_data, sizeof(int_data));
    off += sizeof(int_data);

    memset(&t, 0, sizeof(t));
    t.info = BTF_KIND_FUNC_PROTO << 24;
    t.type = 1;
    memcpy(buf + off, &t, sizeof(t));
    off += sizeof(t);

    memset(&t, 0, sizeof(t));
    t.name_off = 14;
    t.info = (BTF_KIND_FUNC << 24) | linkage;
    t.type = 3;
    memcpy(buf + off, &t, sizeof(t));
    off += sizeof(t);

    type_bytes = off - sizeof(hdr);
    memcpy(buf + off, strings, sizeof(strings) - 1);

    hdr.magic = BTF_MAGIC;
    hdr.version = BTF_VERSION;
    hdr.hdr_len = sizeof(hdr);
    hdr.type_off = 0;
    hdr.type_len = type_bytes;
    hdr.str_off = type_bytes;
    hdr.str_len = sizeof(strings) - 1;
    memcpy(buf, &hdr, sizeof(hdr));

    return off + sizeof(strings) - 1;
}

/*
 * Modern BTF uses BTF_KIND_FUNC.vlen for linkage.  Verify GLOBAL linkage
 * loads, and verify the key/value BTF annotations used by Android maps are
 * accepted by BPF_MAP_CREATE.
 */
static int test_btf_func_linkage_and_array(void)
{
    uint8_t blob[sizeof(struct btf_header) + 56 + 18] = {0};
    char log[4096] = {0};
    union bpf_attr a = {0};
    int btf_fd, map_fd, invalid_fd;

    a.btf = (uintptr_t)blob;
    a.btf_size = make_func_btf(blob, 1); /* BTF_FUNC_GLOBAL */
    a.btf_log_buf = (uintptr_t)log;
    a.btf_log_size = sizeof(log);
    a.btf_log_level = 1;
    btf_fd = bpf_call(BPF_BTF_LOAD, &a);
    if (btf_fd < 0) {
        fprintf(stderr, "BTF GLOBAL function linkage rejected: %s; verifier: %s\n",
                strerror(errno), log);
        return 1;
    }

    memset(&a, 0, sizeof(a));
    a.map_type = BPF_MAP_TYPE_ARRAY;
    a.key_size = sizeof(uint32_t);
    a.value_size = sizeof(uint64_t);
    a.max_entries = 1024;
    a.btf_fd = btf_fd;
    a.btf_key_type_id = 1;
    a.btf_value_type_id = 2;
    memcpy(a.map_name, "bpf_btf_array", sizeof("bpf_btf_array"));
    map_fd = bpf_call(BPF_MAP_CREATE, &a);
    if (map_fd < 0) {
        fprintf(stderr, "BTF-annotated Android ARRAY create failed: %s\n",
                strerror(errno));
        close(btf_fd);
        return 1;
    }
    close(map_fd);
    close(btf_fd);

    memset(blob, 0, sizeof(blob));
    memset(log, 0, sizeof(log));
    memset(&a, 0, sizeof(a));
    a.btf = (uintptr_t)blob;
    a.btf_size = make_func_btf(blob, 3); /* invalid linkage */
    a.btf_log_buf = (uintptr_t)log;
    a.btf_log_size = sizeof(log);
    a.btf_log_level = 1;
    invalid_fd = bpf_call(BPF_BTF_LOAD, &a);
    if (invalid_fd >= 0) {
        close(invalid_fd);
        fprintf(stderr, "invalid BTF FUNC linkage was accepted\n");
        return 1;
    }
    if (errno != EINVAL) {
        fprintf(stderr, "invalid BTF FUNC linkage returned %s, expected EINVAL\n",
                strerror(errno));
        return 1;
    }

    puts("PASS BTF FUNC linkage and BTF-annotated Android ARRAY map");
    return 0;
}

/*
 * Kprobe tracing programs need all four split no-fault probe-read helpers.
 * Loading validates helper dispatch and verifier argument contracts without
 * attaching a probe or reading any live process/kernel address.
 */
static int test_kprobe_probe_read_helper(enum bpf_func_id helper)
{
    static const char license[] = "GPL";
    char log[4096] = {0};
    struct bpf_insn insns[] = {
        { .code = BPF_ALU64 | BPF_MOV | BPF_X,
          .dst_reg = BPF_REG_6, .src_reg = BPF_REG_1 },
        { .code = BPF_ALU64 | BPF_MOV | BPF_X,
          .dst_reg = BPF_REG_1, .src_reg = BPF_REG_10 },
        { .code = BPF_ALU64 | BPF_ADD | BPF_K,
          .dst_reg = BPF_REG_1, .imm = -8 },
        { .code = BPF_ALU64 | BPF_MOV | BPF_K,
          .dst_reg = BPF_REG_2, .imm = 8 },
        { .code = BPF_LDX | BPF_MEM | BPF_DW,
          .dst_reg = BPF_REG_3, .src_reg = BPF_REG_6, .off = 0 },
        { .code = BPF_JMP | BPF_CALL, .imm = helper },
        { .code = BPF_ALU64 | BPF_MOV | BPF_K, .dst_reg = BPF_REG_0 },
        { .code = BPF_JMP | BPF_EXIT },
    };
    union bpf_attr a = {0};
    int fd;

    a.prog_type = BPF_PROG_TYPE_KPROBE;
    a.insn_cnt = sizeof(insns) / sizeof(insns[0]);
    a.insns = (uintptr_t)insns;
    a.license = (uintptr_t)license;
    a.log_buf = (uintptr_t)log;
    a.log_size = sizeof(log);
    a.log_level = 1;

    fd = bpf_call(BPF_PROG_LOAD, &a);
    if (fd < 0) {
        fprintf(stderr, "KPROBE helper %u failed to load: %s; verifier: %s\n",
                (unsigned int)helper, strerror(errno), log);
        return 1;
    }

    close(fd);
    printf("PASS KPROBE helper %u is available to tracing programs\n",
           (unsigned int)helper);
    return 0;
}

static int test_kprobe_attach_cookie_helper(void)
{
    static const char license[] = "GPL";
    char log[4096] = {0};
    struct bpf_insn insns[] = {
        { .code = BPF_JMP | BPF_CALL,
          .imm = BPF_FUNC_get_attach_cookie },
        { .code = BPF_JMP | BPF_EXIT },
    };
    union bpf_attr a = {0};
    int fd;

    a.prog_type = BPF_PROG_TYPE_KPROBE;
    a.insn_cnt = sizeof(insns) / sizeof(insns[0]);
    a.insns = (uintptr_t)insns;
    a.license = (uintptr_t)license;
    a.log_buf = (uintptr_t)log;
    a.log_size = sizeof(log);
    a.log_level = 1;

    fd = bpf_call(BPF_PROG_LOAD, &a);
    if (fd < 0) {
        fprintf(stderr, "KPROBE get_attach_cookie failed to load: %s; verifier: %s\n",
                strerror(errno), log);
        return 1;
    }

    close(fd);
    puts("PASS KPROBE get_attach_cookie helper is available");
    return 0;
}

/* Check verifier dispatch without installing traffic filters on the device. */
static int test_relative_read(enum bpf_prog_type type, int expected)
{
    static const char license[] = "GPL";
    char log[16384] = {0};
    struct bpf_insn insns[] = {
        { .code = BPF_ALU64 | BPF_MOV | BPF_K, .dst_reg = 2, .imm = 0 },
        { .code = BPF_ALU64 | BPF_MOV | BPF_X, .dst_reg = 3, .src_reg = 10 },
        { .code = BPF_ALU64 | BPF_ADD | BPF_K, .dst_reg = 3, .imm = -8 },
        { .code = BPF_ALU64 | BPF_MOV | BPF_K, .dst_reg = 4, .imm = 1 },
        { .code = BPF_ALU64 | BPF_MOV | BPF_K, .dst_reg = 5, .imm = BPF_HDR_START_NET },
        { .code = BPF_JMP | BPF_CALL, .imm = BPF_FUNC_skb_load_bytes_relative },
        { .code = BPF_ALU64 | BPF_MOV | BPF_K, .dst_reg = 0, .imm = 1 },
        { .code = BPF_JMP | BPF_EXIT },
    };
    union bpf_attr a = {0};
    int fd, saved_errno;
    a.prog_type = type;
    if (type == BPF_PROG_TYPE_CGROUP_SKB)
        a.expected_attach_type = BPF_CGROUP_INET_EGRESS;
    a.insn_cnt = sizeof(insns) / sizeof(insns[0]);
    a.insns = (uintptr_t)insns;
    a.license = (uintptr_t)license;
    a.log_buf = (uintptr_t)log;
    a.log_size = sizeof(log);
    a.log_level = 1;
    fd = bpf_call(BPF_PROG_LOAD, &a);
    saved_errno = errno;
    if (fd >= 0 && type == BPF_PROG_TYPE_CGROUP_SKB) {
        union bpf_attr bad = a;
        int invalid;
        bad.expected_attach_type = 0xffffffffU;
        invalid = bpf_call(BPF_PROG_LOAD, &bad);
        if (invalid >= 0 || errno != EINVAL) {
            if (invalid >= 0) close(invalid);
            close(fd);
            fprintf(stderr, "invalid expected attach type was not rejected\n");
            return 1;
        }
    }
    if (fd >= 0) {
        struct bpf_prog_info info = {0};
        int reopened;
        memset(&a, 0, sizeof(a));
        a.info.bpf_fd = fd;
        a.info.info_len = sizeof(info);
        a.info.info = (uintptr_t)&info;
        if (bpf_call(BPF_OBJ_GET_INFO_BY_FD, &a) || !info.id ||
            info.type != (uint32_t)type) {
            close(fd);
            fprintf(stderr, "program metadata mismatch\n");
            return 1;
        }
        memset(&a, 0, sizeof(a));
        a.prog_id = info.id;
        reopened = bpf_call(BPF_PROG_GET_FD_BY_ID, &a);
        close(fd);
        if (reopened < 0) { perror("program get by ID"); return 1; }
        close(reopened);
    }
    if (expected ? fd < 0 : (fd >= 0 || saved_errno != EINVAL)) {
        fprintf(stderr, "FAIL header-relative read: type %d, fd %d, errno %d: %s\n",
                type, fd, saved_errno, log);
        return 1;
    }
    printf("PASS header-relative verifier dispatch: type %d (%s)\n",
           type, expected ? "allowed" : "rejected");
    return 0;
}

int main(void)
{
    _Static_assert(BPF_PROG_QUERY == 16 && BPF_MAP_GET_FD_BY_ID == 14,
                   "BPF object command ABI mismatch");
    _Static_assert(BPF_MAP_FREEZE == 22, "BPF syscall ABI mismatch");
    _Static_assert(BPF_FUNC_skb_load_bytes_relative == 68, "BPF helper ABI mismatch");
    _Static_assert(BPF_FUNC_get_attach_cookie == 174, "BPF get_attach_cookie helper ABI mismatch");
    _Static_assert(BPF_HDR_START_MAC == 0 && BPF_HDR_START_NET == 1,
                   "BPF header mode ABI mismatch");
    return test(BPF_MAP_TYPE_HASH) | test(BPF_MAP_TYPE_LRU_HASH) |
           test_blocked_ports_array() |
           test_cgroup_sock_addr_bind_map(BPF_CGROUP_INET4_BIND) |
           test_cgroup_sock_addr_bind_map(BPF_CGROUP_INET6_BIND) |
           test_mmapable_array() |
           test_btf_func_linkage_and_array() |
           test_kprobe_probe_read_helper(BPF_FUNC_probe_read_user) |
           test_kprobe_probe_read_helper(BPF_FUNC_probe_read_kernel) |
           test_kprobe_probe_read_helper(BPF_FUNC_probe_read_user_str) |
           test_kprobe_probe_read_helper(BPF_FUNC_probe_read_kernel_str) |
           test_kprobe_attach_cookie_helper() |
           test_cgroup_skb_socket_lookup_helper(BPF_FUNC_sk_lookup_tcp) |
           test_cgroup_skb_socket_lookup_helper(BPF_FUNC_sk_lookup_udp) |
           test_cgroup_skb_socket_lookup_helper(BPF_FUNC_skc_lookup_tcp) |
           test_relative_read(BPF_PROG_TYPE_SOCKET_FILTER, 1) |
           test_relative_read(BPF_PROG_TYPE_CGROUP_SKB, 1) |
           test_relative_read(BPF_PROG_TYPE_SCHED_CLS, 1) |
           test_relative_read(BPF_PROG_TYPE_XDP, 0);
}
