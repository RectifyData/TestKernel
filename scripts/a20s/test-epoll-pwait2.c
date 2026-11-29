/* SPDX-License-Identifier: GPL-2.0 */
#define _GNU_SOURCE
#include <sys/epoll.h>
#include <sys/syscall.h>
#include <stdint.h>
#include <unistd.h>
#include <errno.h>
#include <stdio.h>
#include <time.h>

#ifndef __NR_epoll_pwait2
#define __NR_epoll_pwait2 441
#endif
struct time64_arg { int64_t sec, nsec; };
static long wait2(int fd, struct epoll_event *ev, const struct time64_arg *ts)
{
    return syscall(__NR_epoll_pwait2,fd,ev,1,ts,0,0);
}
int main(void)
{
    int fd=epoll_create1(EPOLL_CLOEXEC), p[2];
    struct epoll_event ev={.events=EPOLLIN};
    struct time64_arg zero={0,0}, invalid={0,1000000000}, tiny={0,500000};
    struct timespec before, after;
    if(fd<0 || pipe(p)) return 1;
    ev.data.fd=p[0];
    if(epoll_ctl(fd,EPOLL_CTL_ADD,p[0],&ev)) return 2;
    if(wait2(fd,&ev,&zero)!=0) return 3;
    errno=0;
    if(wait2(fd,&ev,&invalid)!=-1 || errno!=EINVAL) return 4;
    if(clock_gettime(CLOCK_MONOTONIC,&before) || wait2(fd,&ev,&tiny)!=0 ||
       clock_gettime(CLOCK_MONOTONIC,&after)) return 5;
    int64_t ns=(after.tv_sec-before.tv_sec)*INT64_C(1000000000)+after.tv_nsec-before.tv_nsec;
    if(ns<tiny.nsec) return 6;
    if(write(p[1],"x",1)!=1 || wait2(fd,&ev,0)!=1 || ev.data.fd!=p[0]) return 7;
    close(p[0]);close(p[1]);close(fd);
    puts("PASS: zero, invalid, nanosecond timeout, ready event");
    return 0;
}
