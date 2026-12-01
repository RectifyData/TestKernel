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
  /* Assembler-verified instruction words; compare lane results independently. */
  for(unsigned size=0;size<4;size++){
    unsigned bits=8u<<size;unsigned long mask=~0UL>>(64-bits);
    __uint128_t expected=0;
    v[1]=((__uint128_t)0x123456789abcdef0UL<<64)|0xff00ff00ff00ff00UL;
    v[2]=((__uint128_t)0xfedcba9876543210UL<<64)|0x0102010201020102UL;
    for(unsigned op=0;op<3;op++){
      expected=0;
      for(unsigned i=0;i<128;i+=bits){
        unsigned long x=(unsigned long)(v[1]>>i)&mask,y=(unsigned long)(v[2]>>i)&mask;
        unsigned long z=op==0?x+y:op==1?x-y:x*y;
        expected|=(__uint128_t)(z&mask)<<i;
      }
      u32 enc=op==0?0x04220020:op==1?0x04220420:0x04226020;
      assert(!sve_emu_handler(&r,enc|(size<<22))&&v[0]==expected);
    }
    r.regs[1]=0xdeadbeef12345678UL;expected=0;
    for(unsigned i=0;i<128;i+=bits)expected|=(__uint128_t)(r.regs[1]&mask)<<i;
    assert(!sve_emu_handler(&r,0x05203820|(size<<22))&&v[0]==expected);
    expected=0;
    for(unsigned i=0;i<128;i+=bits)expected|=((v[1]>>(128-bits-i))&mask)<<i;
    assert(!sve_emu_handler(&r,0x05383820|(size<<22))&&v[0]==expected);
    assert(!sve_emu_handler(&r,0x0420e3e0|(size<<22))&&r.regs[0]==128/bits);
    assert(!sve_emu_handler(&r,0x043fe3e0|(size<<22))&&r.regs[0]==17*(128/bits));
  }
  v[0]=0x1234;assert(!sve_emu_handler(&r,0x04213c40)&&v[0]==(((__uint128_t)0x1234&v[2])|(v[1]&~v[2])));
  __uint128_t expected=0;
  for(unsigned i=0;i<128;i+=64){unsigned long x=(unsigned long)(v[1]>>i),y=(unsigned long)(v[2]>>i);expected|=(__uint128_t)(x^((y<<1)|(y>>63)))<<i;}
  assert(!sve_emu_handler(&r,0x4522f420)&&v[0]==expected);
  for(unsigned i=0;i<32;i++)src[i]=(u8)(i*13+7);
  r.regs[1]=(unsigned long)src;
  assert(!sve_emu_handler(&r,0x85804020));memcpy(&expected,src,16);assert(v[0]==expected);
  r.regs[1]=(unsigned long)dst;memset(dst,0x77,32);
  assert(!sve_emu_handler(&r,0xe5804020));assert(!memcmp(dst,src,16)&&dst[16]==0x77);
  r.sp=(unsigned long)(src+16);
  assert(!sve_emu_handler(&r,0x85bf5fe2)&&v[2]==expected);
  unsigned long prev=r.pc;r.regs[1]=(unsigned long)src;v[0]=0x42;bad_read=(unsigned long)(src+5);
  assert(!sve_emu_handler(&r,0x85804020)&&v[0]==0x42&&r.pc==prev&&fault==bad_read);
  bad_read=0;assert(!sve_emu_handler(&r,0x85804020)&&v[0]==expected);
  r.regs[1]=(unsigned long)dst;memset(dst,0x77,32);bad_write=(unsigned long)(dst+4);prev=r.pc;
  assert(!sve_emu_handler(&r,0xe5804020)&&r.pc==prev&&fault==bad_write);
  assert(!memcmp(dst,src,4));for(unsigned i=4;i<32;i++)assert(dst[i]==0x77);
  bad_write=0;assert(!sve_emu_handler(&r,0xe5804020)&&!memcmp(dst,src,16));
  /* A20s enables TBI0: tagged pointers access the same low-half address. */
  r.regs[1]=0xff00000000000000UL|(unsigned long)src;
  v[0]=0;assert(!sve_emu_handler(&r,0x85804020)&&v[0]==expected);
  assert(r.regs[1]==(0xff00000000000000UL|(unsigned long)src));
  r.regs[1]=0x1200000000000000UL|(unsigned long)dst;
  memset(dst,0x77,32);assert(!sve_emu_handler(&r,0xe5804020)&&!memcmp(dst,src,16));
  r.regs[1]=0x0080000000000000UL;prev=r.pc;
  assert(!sve_emu_handler(&r,0x85804020)&&r.pc==prev&&fault==r.regs[1]);
  assert(preempt_depth==0);
  /* Independent assembler encodings for BIC, DUP from SP, DUP immediate and INDEX. */
  v[1]=((__uint128_t)0x123456789abcdef0UL<<64)|0xff00ff00ff00ff00UL;
  v[2]=((__uint128_t)0xfedcba9876543210UL<<64)|0x0102010201020102UL;
  assert(!sve_emu_handler(&r,0x04e23020)&&v[0]==(v[1]&~v[2]));
  r.sp=0x123456789abcdef0UL;
  assert(!sve_emu_handler(&r,0x05e03be0)&&v[0]==(((__uint128_t)r.sp<<64)|r.sp));
  assert(!sve_emu_handler(&r,0x05a03be0)&&v[0]==(((__uint128_t)0x9abcdef09abcdef0UL<<64)|0x9abcdef09abcdef0UL));
  assert(!sve_emu_handler(&r,0x2538dfe0)&&v[0]==~(__uint128_t)0);
  assert(!sve_emu_handler(&r,0x2578c540)&&v[0]==(((__uint128_t)0x002a002a002a002aUL<<64)|0x002a002a002a002aUL));
  assert(!sve_emu_handler(&r,0x25f8f000)&&v[0]==(((__uint128_t)0xffffffffffff8000UL<<64)|0xffffffffffff8000UL));
  assert(!sve_emu_handler(&r,0x042f4200));
  for(unsigned i=0;i<16;i++)assert((u8)(v[0]>>(8*i))==(u8)(-16+(int)i*15));
  assert(!sve_emu_handler(&r,0x04f041ff)&&v[31]==(((__uint128_t)~0UL<<64)|15));
  unsigned long prior=r.pc;assert(sve_emu_handler(&r,0x2538ffe0)==1&&r.pc==prior);
  unsigned long pc=r.pc;assert(sve_emu_handler(&r,0x2518e3e0)==1&&r.pc==pc); /* PTRUE unsupported */
  r.pstate=PSR_MODE32_BIT;assert(sve_emu_handler(&r,0x04bf5020)==1);
  r.pstate=1;assert(sve_emu_handler(&r,0x04bf5020)==1);r.pstate=0;
  fs=0;assert(sve_emu_handler(&r,0x04bf5020)==1);fs=USER_DS;
  unsigned old=registered;assert(!sve_emu_init()&&registered==old);
  assert(sve_emu_setup(NULL)==-EINVAL);assert(!sve_emu_setup("1"));assert(!sve_emu_init()&&registered==old+23);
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
  assert(mops_handler(&r,0x1dc10440)==1);assert(mops_handler(&r,0x19010441)==1);assert(mops_handler(&r,0x19c1c440)==1);
  assert(mops_handler(&r,0x19410440)==1);r.regs[0]=ULONG_MAX-1;r.regs[2]=64;{unsigned long pc=r.pc;assert(!mops_handler(&r,0x19010440)&&r.pc==pc&&fault==((ULONG_MAX-1)&MOPS_ADDR_MASK));}
  assert(mops_enabled);assert(mops_setup(NULL)==-EINVAL);
  assert(!mops_setup("0")&&!mops_enabled);assert(!mops_init()&&registered==0);
  assert(!mops_setup("1")&&mops_enabled);assert(!mops_init()&&registered==9);
  r.regs[0]=0xab80000000000100UL;r.regs[2]=1;{unsigned long pc=r.pc;assert(!mops_handler(&r,0x1d010440)&&r.pc==pc&&fault==0x0080000000000100UL);}
  {struct pt_regs q={0};q.regs[0]=ULONG_MAX;q.regs[1]=ULONG_MAX;q.regs[2]=0;sequence(&q,0x19010440,0x19410440,0x19810440);}
  /* All 108 FEAT_MOPS encodings: 16 hints * 3 stages * 2 copy
   * families, plus 4 hints * 3 SET stages. Check hook routing too. */
  for(unsigned family=0;family<3;family++){
    unsigned variants=family==2?4:16;
    for(unsigned opt=0;opt<variants;opt++){
      u32 base=(family==0?0x19010440:family==1?0x1d010440:0x19c10440)|(opt<<12);
      u32 step=family==2?0x4000:0x400000;
      for(unsigned stage=0;stage<3;stage++){
        unsigned matches=0;u32 word=base+stage*step;
        for(unsigned h=0;h<ARRAY_SIZE(mops_hooks);h++)
          if((word&mops_hooks[h].instr_mask)==mops_hooks[h].instr_val)matches++;
        assert(matches==1);
      }
      struct pt_regs q={0};
      memset(src,0x5a,sizeof(src));memset(dst,0x77,sizeof(dst));
      q.regs[0]=0xb400000000000000UL|(unsigned long)(dst+3);
      q.regs[1]=family==2?0x5a:0xa100000000000000UL|(unsigned long)(src+5);
      q.regs[2]=8199;
      sequence(&q,base,base+step,base+2*step);
      for(unsigned i=0;i<8199;i++)assert(dst[i+3]==0x5a);
      assert(dst[2]==0x77&&dst[8202]==0x77);
      assert(q.regs[0]==(0xb400000000000000UL|(unsigned long)(dst+8202)));
      if(family!=2)assert(q.regs[1]==(0xa100000000000000UL|(unsigned long)(src+8204)));
    }
  }
  /* Tag differences must not affect overlap direction. */
  memset(src,0,sizeof(src));for(unsigned i=0;i<128;i++)src[i]=(u8)i;
  struct pt_regs tagged={0};
  tagged.regs[0]=0x1200000000000000UL|(unsigned long)(src+8);
  tagged.regs[1]=0xfe00000000000000UL|(unsigned long)src;tagged.regs[2]=64;
  sequence(&tagged,0x1d01f440,0x1d41f440,0x1d81f440);
  assert(tagged.pstate&PSR_N_BIT);
  for(unsigned i=0;i<64;i++)assert(src[i+8]==(u8)i);
  assert(tagged.regs[0]==(0x1200000000000000UL|(unsigned long)(src+8)));
  move_cases();sve_cases();
  puts("PASS: all 108 non-MTE MOPS encodings, tagged pointers, copy/fill, 21 overlap cases, reverse fault/retry, SVE/SVE2 arithmetic, memory, scalar counts, fault paths, mode guards, default-on MOPS and opt-out");
}
TEST
cc -std=gnu99 -Wall -Wextra -Werror -I "$tmp/stubs" -I "$root/arch/arm64/kernel" "$tmp/test.c" -o "$tmp/test"
"$tmp/test"
