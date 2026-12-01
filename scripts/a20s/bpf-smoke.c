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
    int fd, duplicate = -1, rc = 1;
    a.map_type = type;
    a.key_size = sizeof(key);
    a.value_size = sizeof(value);
    a.max_entries = 8;
    fd = bpf_call(BPF_MAP_CREATE, &a);
    if (fd < 0) { perror("map create"); return 1; }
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
    if (duplicate >= 0) close(duplicate);
    close(fd);
    return rc;
}

int main(void)
{
    _Static_assert(BPF_MAP_FREEZE == 22, "BPF syscall ABI mismatch");
    return test(BPF_MAP_TYPE_HASH) | test(BPF_MAP_TYPE_LRU_HASH);
}
