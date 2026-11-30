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
struct pt_regs { unsigned long regs[31],pstate,pc,sp; };
struct fpsimd_state { __uint128_t vregs[32]; };
static struct { struct { struct fpsimd_state fpsimd_state; } thread; } mock_task;
#define current (&mock_task)
static int preempt_depth, saves, loads;
static void preempt_disable(void){preempt_depth++;}
static void preempt_enable(void){assert(preempt_depth>0);preempt_depth--;}
static void fpsimd_preserve_current_state(void){assert(preempt_depth);saves++;}
static void fpsimd_update_current_state(struct fpsimd_state *s){assert(preempt_depth&&s==&current->thread.fpsimd_state);loads++;}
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
for f in linux/{init,kernel,mm,sched,uaccess,preempt}.h asm/{ptrace,traps,fpsimd}.h; do
    echo '#include "common.h"' >"$tmp/stubs/$f"
done
cat >"$tmp/test.c" <<'TEST'
#include "mops_emu.c"
#include "sve_emu.c"
static u8 src[16384] __attribute__((aligned(4096))), dst[16384] __attribute__((aligned(4096)));
static void sequence(struct pt_regs *r,u32 p,u32 m,u32 e){
  unsigned int rounds=0;unsigned long pc=r->pc;
  assert(mops_handler(r,p)==0 && r->pc==pc+4);
  do {assert(mops_handler(r,m)==0);assert(++rounds<10);}while(r->pc==pc+4);
  assert(r->pc==pc+8);assert(mops_handler(r,e)==0 && r->pc==pc+12);assert(r->regs[2]==0);
}
static void move_cases(void){
  static u8 a[16384], expected[16384];
  const unsigned lens[]={0,1,4095,4096,4097,8192,8199};
  for(unsigned i=0;i<sizeof(lens)/sizeof(*lens);i++)for(unsigned dir=0;dir<3;dir++){
    unsigned n=lens[i], d=dir==0?11:dir==1?3:7, s=dir==0?3:dir==1?11:7;
    for(unsigned j=0;j<sizeof(a);j++)a[j]=(u8)(j*37+19);
    memcpy(expected,a,sizeof(a));memmove(expected+d,expected+s,n);
    struct pt_regs r={0};r.regs[0]=(unsigned long)(a+d);r.regs[1]=(unsigned long)(a+s);r.regs[2]=n;
    sequence(&r,0x1d010440,0x1d410440,0x1d810440);
    assert(!memcmp(a,expected,sizeof(a)));
    assert(!!(r.pstate&PSR_N_BIT)==(d>s&&d-s<n));
  }
  for(unsigned j=0;j<sizeof(a);j++)a[j]=(u8)(j*17+1);
  memcpy(expected,a,sizeof(a));memmove(expected+4,expected,64);
  struct pt_regs r={0};r.regs[0]=(unsigned long)(a+4);r.regs[1]=(unsigned long)a;r.regs[2]=64;
  assert(!mops_handler(&r,0x1d010440)&&r.pc==4&&(r.pstate&PSR_N_BIT));
  assert(!mops_handler(&r,0x1d410440)&&r.pc==8);
  bad_write=(unsigned long)(a+61);
  assert(!mops_handler(&r,0x1d810440)&&r.pc==8&&r.regs[2]==58&&fault==bad_write);
  bad_write=0;assert(!mops_handler(&r,0x1d810440)&&r.pc==12&&r.regs[2]==0);
  assert(!memcmp(a,expected,sizeof(a)));
}
static void sve_cases(void){
  struct pt_regs r={0};
  __uint128_t *v=current->thread.fpsimd_state.vregs;
  assert(!sve_emu_handler(&r,0x04bf5020)&&r.regs[0]==16);
  assert(!sve_emu_handler(&r,0x04bf57e0)&&r.regs[0]==(unsigned long)-16L);
  r.sp=1024;assert(!sve_emu_handler(&r,0x043f57ff)&&r.sp==1008);
  r.regs[2]=10;assert(!sve_emu_handler(&r,0x04625061)&&r.regs[1]==16);
  v[1]=((__uint128_t)0x5555<<64)|0xaa55;v[2]=((__uint128_t)0x0f0f<<64)|0xff00;
  assert(!sve_emu_handler(&r,0x04223020)&&v[0]==(v[1]&v[2]));
  assert(!sve_emu_handler(&r,0x04623020)&&v[0]==(v[1]|v[2]));
  assert(!sve_emu_handler(&r,0x04a23020)&&v[0]==(v[1]^v[2]));
  assert(!sve_emu_handler(&r,0x0420bc20)&&v[0]==v[1]);
  v[0]=0x1234;assert(!sve_emu_handler(&r,0x04213840)&&v[0]==((__uint128_t)0x1234^v[1]^v[2]));
  v[0]=0x1234;assert(!sve_emu_handler(&r,0x04613840)&&v[0]==((__uint128_t)0x1234^(v[1]&~v[2])));
  assert(saves==6&&loads==6&&preempt_depth==0);
  unsigned long pc=r.pc;assert(sve_emu_handler(&r,0x2518e3e0)==1&&r.pc==pc); /* PTRUE unsupported */
  r.pstate=PSR_MODE32_BIT;assert(sve_emu_handler(&r,0x04bf5020)==1);
  r.pstate=1;assert(sve_emu_handler(&r,0x04bf5020)==1);r.pstate=0;
  fs=0;assert(sve_emu_handler(&r,0x04bf5020)==1);fs=USER_DS;
  unsigned old=registered;assert(!sve_emu_init()&&registered==old);
  assert(sve_emu_setup(NULL)==-EINVAL);assert(!sve_emu_setup("1"));assert(!sve_emu_init()&&registered==old+9);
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
  assert(mops_handler(&r,0x1d011440)==1);assert(mops_handler(&r,0x19010441)==1);assert(mops_handler(&r,0x19011440)==1);
  assert(mops_handler(&r,0x19410440)==1);r.regs[0]=ULONG_MAX-1;r.regs[2]=64;assert(mops_handler(&r,0x19010440)==1);
  assert(mops_setup(NULL)==-EINVAL);assert(mops_init()==0&&registered==0);assert(!mops_setup("1"));assert(!mops_init()&&registered==9);
  move_cases();sve_cases();
  puts("PASS: copy/fill, 21 overlap cases, reverse fault/retry, SVE/SVE2 operations, mode guards, opt-in");
}
TEST
cc -std=gnu99 -Wall -Wextra -Werror -I "$tmp/stubs" -I "$root/arch/arm64/kernel" "$tmp/test.c" -o "$tmp/test"
"$tmp/test"
