/* SPDX-License-Identifier: GPL-2.0-only */
/* Run as a privileged user on the target kernel, not on the build host. */
#include <errno.h>
#include <linux/bpf.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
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
static int test_blocked_ports_array(void)
{
    union bpf_attr a = {0};
    uint32_t key = 1023;
    uint64_t value = 0x8000000000000001ULL;
    uint64_t result = 0;
    int fd, rc = 1;

    a.map_type = BPF_MAP_TYPE_ARRAY;
    a.key_size = sizeof(key);
    a.value_size = sizeof(value);
    a.max_entries = 1024;
    memcpy(a.map_name, "blocked_ports_m", sizeof("blocked_ports_m"));

    fd = bpf_call(BPF_MAP_CREATE, &a);
    if (fd < 0) {
        perror("blocked_ports_map create");
        return 1;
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
        fprintf(stderr, "blocked_ports_map lookup mismatch: %#llx\\n",
                (unsigned long long)result);
        goto out;
    }

    printf("PASS Android netd blocked_ports_map: ARRAY int/u64 x 1024\\n");
    rc = 0;
out:
    close(fd);
    return rc;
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
    _Static_assert(BPF_HDR_START_MAC == 0 && BPF_HDR_START_NET == 1,
                   "BPF header mode ABI mismatch");
    return test(BPF_MAP_TYPE_HASH) | test(BPF_MAP_TYPE_LRU_HASH) |
           test_blocked_ports_array() |
           test_relative_read(BPF_PROG_TYPE_SOCKET_FILTER, 1) |
           test_relative_read(BPF_PROG_TYPE_CGROUP_SKB, 1) |
           test_relative_read(BPF_PROG_TYPE_SCHED_CLS, 1) |
           test_relative_read(BPF_PROG_TYPE_XDP, 0);
}
