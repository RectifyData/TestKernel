/* SPDX-License-Identifier: GPL-2.0-only */
/* Compile on host; execute on target. No changes to system files. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/epoll.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <unistd.h>
#ifndef F_DUPFD_QUERY
#define F_DUPFD_QUERY 1027
#endif
#ifndef PR_GET_AUXV
#define PR_GET_AUXV 0x41555856
#endif
#define TEST_CLOSE_RANGE 436
#define TEST_EPOLL_PWAIT2 441
#define TEST_PIDFD_OPEN 434
#define TEST_PROCESS_MRELEASE 448
#define TEST_PIDFD_SEND_SIGNAL 424
static void check(int ok, const char *what)
{
    if (!ok) {
        fprintf(stderr, "FAIL: %s (errno=%d)\n", what, errno);
        exit(1);
    }
}
int main(void)
{
    int fd = open("/dev/null", O_RDONLY), copy, independent, ep, pidfd;
    struct epoll_event event;
    struct { int64_t sec, nsec; } timeout = {0, 1000};
    unsigned char auxv[32];
    check(fd >= 0, "open");
    copy = dup(fd);
    independent = open("/dev/null", O_RDONLY);
    check(copy >= 0 && independent >= 0, "allocate descriptors");
    check(fcntl(fd, F_DUPFD_QUERY, copy) == 1, "same open file");
    check(fcntl(fd, F_DUPFD_QUERY, independent) == 0, "different open file");
    check(syscall(TEST_CLOSE_RANGE, copy, copy, 4U) == 0, "close_range CLOEXEC");
    check(fcntl(copy, F_GETFD) == FD_CLOEXEC, "CLOEXEC set");
    check(syscall(TEST_CLOSE_RANGE, copy, copy, 2U) == 0, "close_range UNSHARE");
    check(fcntl(copy, F_GETFD) == -1 && errno == EBADF, "descriptor closed");
    check(syscall(TEST_CLOSE_RANGE, 5U, 4U, 0U) == -1 && errno == EINVAL,
          "invalid descriptor range");
    check(prctl(PR_GET_AUXV, auxv, sizeof(auxv), 0UL, 0UL) >= (int)sizeof(auxv),
          "PR_GET_AUXV");
    ep = epoll_create1(EPOLL_CLOEXEC);
    check(ep >= 0, "epoll_create1");
    check(syscall(TEST_EPOLL_PWAIT2, ep, &event, 1, &timeout, NULL, 0UL) == 0,
          "epoll_pwait2 timeout");
    timeout.nsec = 1000000000;
    check(syscall(TEST_EPOLL_PWAIT2, ep, &event, 1, &timeout, NULL, 0UL) == -1 &&
          errno == EINVAL, "epoll_pwait2 invalid time");
    pidfd = syscall(TEST_PIDFD_OPEN, getpid(), 0U);
    check(pidfd >= 0, "pidfd_open");
    check(syscall(TEST_PIDFD_SEND_SIGNAL, pidfd, 0, NULL, 0U) == 0,
          "pidfd_send_signal existence check");
    check(syscall(TEST_PROCESS_MRELEASE, pidfd, 1U) == -1 &&
          errno == EINVAL, "process_mrelease invalid flags");
    check(syscall(TEST_PROCESS_MRELEASE, -1, 0U) == -1 &&
          errno == EBADF, "process_mrelease invalid fd");
    check(syscall(TEST_PROCESS_MRELEASE, fd, 0U) == -1 &&
          errno == EBADF, "process_mrelease rejects non-pidfd");
    check(syscall(TEST_PROCESS_MRELEASE, pidfd, 0U) == -1 &&
          errno == EINVAL, "process_mrelease must not reap a live process");
    close(pidfd);
    close(ep);
    close(independent);
    close(fd);
    puts("PASS: modern ABI smoke tests");
    return 0;
}
