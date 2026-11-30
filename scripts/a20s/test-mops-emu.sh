#!/bin/bash
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/stubs/linux" "$tmp/stubs/asm"
cat >"$tmp/stubs/common.h" <<'STUB'
#ifndef STUB_COMMON
#define STUB_COMMON
#include <stdbool.h>
#include <stdint.h>
#include <limits.h>
#include <stddef.h>
#include <string.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
typedef uint32_t u32; typedef uint8_t u8;
#define __init
#define __user
#define PAGE_SIZE 4096UL
#define PAGE_MASK (~(PAGE_SIZE-1))
#define PSR_N_BIT 0x80000000UL
#define PSR_Z_BIT 0x40000000UL
#define PSR_C_BIT 0x20000000UL
#define PSR_V_BIT 0x10000000UL
#define PSR_MODE_MASK 15
#define PSR_MODE32_BIT 16
#define PSR_MODE_EL0t 0
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define min(a,b) ((a)<(b)?(a):(b))
#define USER_DS 1
#define segment_eq(a,b) ((a)==(b))
static int fs=USER_DS;
#define get_fs() fs
struct pt_regs { unsigned long regs[31],pstate,pc; };
#define user_mode(r) (((r)->pstate & PSR_MODE_MASK)==0)
#define compat_user_mode(r) (((r)->pstate & PSR_MODE32_BIT)!=0)
struct undef_hook { unsigned int instr_mask,instr_val; unsigned long pstate_mask,pstate_val; int (*fn)(struct pt_regs *,u32); };
static unsigned long fault, bad_read, bad_write;
static unsigned int registered;
static void arm64_notify_segfault(struct pt_regs *r,unsigned long a) {(void)r;fault=a;}
static int read_byte(u8 *v,u8 *p){if((unsigned long)p==bad_read)return 1;*v=*p;return 0;}
static int write_byte(u8 v,u8 *p){if((unsigned long)p==bad_write)return 1;*p=v;return 0;}
#define get_user(v,p) read_byte(&(v),(p))
#define put_user(v,p) write_byte((v),(p))
#define pr_info(...) ((void)0)
static void register_undef_hook(struct undef_hook *h){assert(h->fn);registered++;}
static int kstrtobool(char *s,bool *v){if(!s)return -1;*v=strcmp(s,"1")==0;return 0;}
#define early_param(a,b)
#define late_initcall(a)
#endif
STUB
for f in linux/{init,kernel,mm,sched,uaccess}.h asm/{ptrace,traps}.h; do
    echo '#include "common.h"' >"$tmp/stubs/$f"
done
cat >"$tmp/test.c" <<'TEST'
#include "mops_emu.c"
static u8 src[16384] __attribute__((aligned(4096))), dst[16384] __attribute__((aligned(4096)));
static void sequence(struct pt_regs *r,u32 p,u32 m,u32 e){
  unsigned int rounds=0;unsigned long pc=r->pc;
  assert(mops_handler(r,p)==0 && r->pc==pc+4);
  do {assert(mops_handler(r,m)==0);assert(++rounds<10);}while(r->pc==pc+4);
  assert(r->pc==pc+8);assert(mops_handler(r,e)==0 && r->pc==pc+12);assert(r->regs[2]==0);
}
int main(void){
  unsigned long lens[]={0,1,4095,4096,4097,8192,8199};
  for(unsigned i=0;i<sizeof(lens)/sizeof(*lens);i++){
    unsigned long n=lens[i];struct pt_regs r={0};
    memset(src,0x39,sizeof(src));memset(dst,0x77,sizeof(dst));
    r.regs[0]=(unsigned long)(dst+3);r.regs[1]=(unsigned long)(src+5);r.regs[2]=n;
    sequence(&r,0x19010440,0x19410440,0x19810440);
    assert(!memcmp(dst+3,src+5,n));assert(dst[2]==0x77&&dst[3+n]==0x77);
    assert(r.regs[0]==(unsigned long)(dst+3+n));assert(r.regs[1]==(unsigned long)(src+5+n));assert((r.pstate&MOPS_NZCV)==PSR_C_BIT);
    memset(dst,0x77,sizeof(dst));memset(&r,0,sizeof(r));r.regs[0]=(unsigned long)(dst+7);r.regs[1]=0x1234;r.regs[2]=n;
    sequence(&r,0x19c10440,0x19c14440,0x19c18440);
    for(unsigned long j=0;j<n;j++)assert(dst[7+j]==0x34);
    assert(dst[6]==0x77&&dst[7+n]==0x77);
  }
  struct pt_regs r={0};r.regs[0]=(unsigned long)dst;r.regs[1]=(unsigned long)src;r.regs[2]=64;bad_write=(unsigned long)(dst+5);
  assert(!mops_handler(&r,0x19010440));assert(r.pc==0&&r.regs[2]==59&&fault==bad_write);bad_write=0;
  assert(!mops_handler(&r,0x19010440));assert(r.regs[2]==0&&r.pc==4);
  r.pstate=PSR_MODE32_BIT;assert(mops_handler(&r,0x19010440)==1);r.pstate=1;assert(mops_handler(&r,0x19010440)==1);r.pstate=0;
  assert(mops_handler(&r,0x1d010440)==1);assert(mops_handler(&r,0x19010441)==1);assert(mops_handler(&r,0x19011440)==1);
  assert(mops_handler(&r,0x19410440)==1);r.regs[0]=ULONG_MAX-1;r.regs[2]=64;assert(mops_handler(&r,0x19010440)==1);
  assert(mops_setup(NULL)==-EINVAL);assert(mops_init()==0&&registered==0);assert(!mops_setup("1"));assert(!mops_init()&&registered==6);
  puts("PASS: 14 copy/fill cases, fault/retry, malformed and unsupported opcodes, mode guards, overflow, opt-in");
}
TEST
cc -std=gnu99 -Wall -Wextra -Werror -I "$tmp/stubs" -I "$root/arch/arm64/kernel" "$tmp/test.c" -o "$tmp/test"
"$tmp/test"
