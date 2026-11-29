/* SPDX-License-Identifier: GPL-2.0 */
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#ifndef MADV_WIPEONFORK
#define MADV_WIPEONFORK 18
#define MADV_KEEPONFORK 19
#endif
static int check(volatile unsigned char *p, size_t n, unsigned char want) {
    pid_t child = fork(); int status; size_t i;
    if (child < 0) return 1;
    if (!child) { for (i=0;i<n;i++) if(p[i]!=want) _exit(2); _exit(0); }
    if (waitpid(child,&status,0)!=child || !WIFEXITED(status) || WEXITSTATUS(status)) return 1;
    for(i=0;i<n;i++) if(p[i]!=0x5a) return 1;
    return 0;
}
int main(void) {
    long pagesize=sysconf(_SC_PAGESIZE); if(pagesize<=0) return 1;
    size_t n=(size_t)pagesize*2, i;
    unsigned char *p=mmap(NULL,n,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    if(p==MAP_FAILED) return 1;
    for(i=0;i<n;i++) p[i]=0x5a;
    if(madvise(p,n,MADV_WIPEONFORK)||check(p,n,0)||madvise(p,n,MADV_KEEPONFORK)||check(p,n,0x5a)) {perror("wipe/keep test");return 1;}
    unsigned char *s=mmap(NULL,n,PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
    if(s==MAP_FAILED) return 1;
    errno=0; if(madvise(s,n,MADV_WIPEONFORK)!=-1||errno!=EINVAL) return 1;
    munmap(s,n); munmap(p,n); puts("PASS: wipe, keep, parent retention, shared rejection");return 0;
}
