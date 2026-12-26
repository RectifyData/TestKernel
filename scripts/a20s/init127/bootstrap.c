/*
 * A20s system-root first-stage bootstrap for an Android 17 GSI.
 * The kernel mounts p63 as / and invokes /init with argc=1. The GSI's
 * /system/bin/init is second-stage-only, so this shim performs early mounts
 * and execs it with the required selinux_setup stage argument.
 * Freestanding static AArch64 ELF: no libc or dynamic linker dependency.
 */
typedef unsigned long u64;
typedef long s64;
typedef unsigned int u32;
#define AT_FDCWD (-100)
#define EEXIST 17
#define MS_RDONLY 1UL
#define MS_NOSUID 2UL
#define MS_NODEV 4UL
#define MS_NOEXEC 8UL
#define S_IFCHR 0020000U
#define S_IFBLK 0060000U
#define O_WRONLY 1UL
#define O_CLOEXEC 02000000UL
#define SYS_mknodat 33
#define SYS_mkdirat 34
#define SYS_mount 40
#define SYS_chdir 49
#define SYS_openat 56
#define SYS_close 57
#define SYS_read 63
#define SYS_write 64
#define SYS_setgroups 159
#define SYS_umask 166
#define SYS_execve 221
#define SYS_exit_group 94

static inline s64 syscall6(s64 n, s64 a0, s64 a1, s64 a2,
                           s64 a3, s64 a4, s64 a5) {
    register s64 x0 __asm__("x0") = a0;
    register s64 x1 __asm__("x1") = a1;
    register s64 x2 __asm__("x2") = a2;
    register s64 x3 __asm__("x3") = a3;
    register s64 x4 __asm__("x4") = a4;
    register s64 x5 __asm__("x5") = a5;
    register s64 x8 __asm__("x8") = n;
    __asm__ volatile("svc 0" : "+r"(x0)
        : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5), "r"(x8)
        : "memory", "cc");
    return x0;
}
static inline s64 sc3(s64 n, s64 a0, s64 a1, s64 a2) {
    return syscall6(n, a0, a1, a2, 0, 0, 0);
}
static inline s64 sc1(s64 n, s64 a0) {
    return syscall6(n, a0, 0, 0, 0, 0, 0);
}
static u64 slen(const char *s) {
    u64 n = 0; while (s[n]) ++n; return n;
}
static void kmsg(const char *s) {
    s64 fd = syscall6(SYS_openat, AT_FDCWD, (s64)"/dev/kmsg",
                      O_WRONLY | O_CLOEXEC, 0, 0, 0);
    if (fd >= 0) {
        syscall6(SYS_write, fd, (s64)s, (s64)slen(s), 0, 0, 0);
        syscall6(SYS_close, fd, 0, 0, 0, 0, 0);
    }
}
__attribute__((noreturn)) static void fail(const char *where) {
    kmsg("<3>a20s-init127: bootstrap failed at ");
    kmsg(where); kmsg("\n");
    sc1(SYS_exit_group, 127);
    for (;;) { }
}

/*
 * Read the live device number from sysfs instead of assuming a dev_t.
 * The major/minor allocation is owned by the running kernel and may differ
 * between boot/recovery kernels or storage configurations.
 */
static u32 parse_dev_component(const char *buf, u64 *pos, u64 len) {
    u32 value = 0;
    u64 digits = 0;

    while (*pos < len && buf[*pos] >= '0' && buf[*pos] <= '9') {
        u32 digit = (u32)(buf[*pos] - '0');
        if (value > (0xfffffU - digit) / 10U)
            fail("sysfs device number overflow");
        value = value * 10U + digit;
        ++*pos;
        ++digits;
    }
    if (!digits)
        fail("malformed sysfs device number");
    return value;
}

static u32 encode_dev(u32 major, u32 minor) {
    if (major > 0xfffU || minor > 0xfffffU)
        fail("unsupported sysfs device number");
    return (minor & 0xffU) | (major << 8) |
           ((minor & ~0xffU) << 12);
}

static u32 block_device_number(const char *path) {
    char buf[32];
    s64 fd = syscall6(SYS_openat, AT_FDCWD, (s64)path,
                      O_CLOEXEC, 0, 0, 0);
    if (fd < 0)
        fail(path);

    s64 count = syscall6(SYS_read, fd, (s64)buf, sizeof(buf) - 1,
                         0, 0, 0);
    syscall6(SYS_close, fd, 0, 0, 0, 0, 0);
    if (count <= 0)
        fail(path);

    u64 pos = 0;
    u64 len = (u64)count;
    u32 major = parse_dev_component(buf, &pos, len);
    if (pos >= len || buf[pos++] != ':')
        fail("malformed sysfs major:minor separator");
    u32 minor = parse_dev_component(buf, &pos, len);

    while (pos < len) {
        char ch = buf[pos++];
        if (ch != '\n' && ch != '\r' && ch != ' ' && ch != '\t')
            fail("trailing data in sysfs device number");
    }

    return encode_dev(major, minor);
}
static void dir(const char *p) {
    s64 r = sc3(SYS_mkdirat, AT_FDCWD, (s64)p, 0755);
    if (r < 0 && r != -EEXIST) fail(p);
}
static void node(const char *p, u32 mode, u32 dev) {
    s64 r = syscall6(SYS_mknodat, AT_FDCWD, (s64)p, (s64)mode, (s64)dev, 0, 0);
    if (r < 0 && r != -EEXIST) fail(p);
}
static void mount_fs(const char *src, const char *dst, const char *type,
                     u64 flags, const char *data) {
    s64 r = syscall6(SYS_mount, (s64)src, (s64)dst, (s64)type,
                     (s64)flags, (s64)data, 0);
    if (r < 0) fail(dst);
}

static int bootstrap(void) {
    static const u32 groups[] = { 3009U };
    static const char path_env[] = "PATH=/system/bin:/system/xbin";
    static const char root_env[] = "ANDROID_ROOT=/system";
    static const char data_env[] = "ANDROID_DATA=/data";
    static const char home_env[] = "HOME=/";
    static const char *envp[] = { path_env, root_env, data_env, home_env, 0 };
    static const char init_path[] = "/system/bin/init";
    static const char stage[] = "selinux_setup";
    static const char *argv[] = { init_path, stage, 0 };

    sc1(SYS_umask, 0);
    sc3(SYS_setgroups, 1, (s64)groups, 0);

    /* Root p63 is already mounted by the kernel. Create first-stage targets. */
    dir("/dev"); dir("/proc"); dir("/sys"); dir("/mnt");
    dir("/debug_ramdisk"); dir("/second_stage_resources");
    dir("/vendor"); dir("/system/product");

    mount_fs("tmpfs", "/dev", "tmpfs", MS_NOSUID, "mode=0755");
    dir("/dev/pts"); dir("/dev/socket"); dir("/dev/dm-user"); dir("/dev/block");

    mount_fs("devpts", "/dev/pts", "devpts", 0, "mode=0620,gid=5");
    mount_fs("proc", "/proc", "proc", 0, 0);
    mount_fs("sysfs", "/sys", "sysfs", 0, 0);

    /* Make kernel logging available before any fallible partition lookup. */
    node("/dev/kmsg", S_IFCHR | 0600, (1U << 8) | 11U);
    node("/dev/random", S_IFCHR | 0666, (1U << 8) | 8U);
    node("/dev/urandom", S_IFCHR | 0666, (1U << 8) | 9U);
    node("/dev/ptmx", S_IFCHR | 0666, (5U << 8) | 2U);
    node("/dev/null", S_IFCHR | 0666, (1U << 8) | 3U);
    node("/dev/console", S_IFCHR | 0600, (5U << 8) | 1U);

    /*
     * Resolve the physical eMMC partitions after sysfs is mounted. Never
     * encode guessed major/minor values into PID 1's block-device nodes.
     */
    node("/dev/block/mmcblk0p64", S_IFBLK | 0600,
         block_device_number("/sys/block/mmcblk0/mmcblk0p64/dev"));
    node("/dev/block/mmcblk0p65", S_IFBLK | 0600,
         block_device_number("/sys/block/mmcblk0/mmcblk0p65/dev"));

    dir("/sys/fs"); dir("/sys/fs/selinux");
    mount_fs("selinuxfs", "/sys/fs/selinux", "selinuxfs", 0, 0);

    /* The capture verified both ext4 filesystems mount read-only. /product
       resolves to /system/product in this GSI system root. */
    mount_fs("/dev/block/mmcblk0p64", "/vendor", "ext4", MS_RDONLY, "noload");
    mount_fs("/dev/block/mmcblk0p65", "/system/product", "ext4", MS_RDONLY, "noload");

    mount_fs("tmpfs", "/mnt", "tmpfs", MS_NOEXEC | MS_NOSUID | MS_NODEV,
             "mode=0755,uid=0,gid=1000");
    dir("/mnt/vendor"); dir("/mnt/product");
    mount_fs("tmpfs", "/debug_ramdisk", "tmpfs",
             MS_NOEXEC | MS_NOSUID | MS_NODEV, "mode=0755,uid=0,gid=0");
    mount_fs("tmpfs", "/second_stage_resources", "tmpfs",
             MS_NOSUID | MS_NODEV, "mode=0755,uid=0,gid=0");

    kmsg("<6>a20s-init127: early mounts ready; exec init selinux_setup\n");
    sc1(SYS_chdir, (s64)"/");
    syscall6(SYS_execve, (s64)init_path, (s64)argv, (s64)envp, 0, 0, 0);
    fail("/system/bin/init selinux_setup");
}
__attribute__((noreturn)) void _start(void) {
    int rc = bootstrap();
    sc1(SYS_exit_group, rc);
    for (;;) { }
}
