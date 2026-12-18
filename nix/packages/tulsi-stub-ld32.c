/* tulsi-stub-ld32: the 32-bit ELF loader stub (environment.ldso32), like
 * tulsi-stub-ld (nix/modules/adopt.nix) but with no libc at all.
 *
 * Built with the host gcc (-m32 -nostdlib), so installing TulsiOS never
 * bootstraps the i686 musl cross toolchain (pkgsi686Linux.pkgsStatic)
 * just for this ~15 KB program. Everything is raw i386 syscalls:
 * write(4), open(5), fork(2), execve(11), access(33), dup2(63), exit(1).
 *
 * Behaviour matches the libc stub: with "Run Anyway" automatic, hand the
 * program to tulsi-run; otherwise explain on stderr and, in a graphical
 * session, open tulsi-adopt in the background. ADOPT and (optionally)
 * RUN are baked in with -D, as before.
 */

static long sys3(long n, long a, long b, long c)
{
    long r;
    __asm__ volatile("int $0x80" : "=a"(r) : "a"(n), "b"(a), "c"(b), "d"(c) : "memory");
    return r;
}

static unsigned long slen(const char *s)
{
    unsigned long n = 0;
    while (s[n])
        n++;
    return n;
}

static const char *getenv_(char **envp, const char *name)
{
    unsigned long nlen = slen(name);
    for (int i = 0; envp[i]; i++) {
        const char *e = envp[i];
        unsigned long j = 0;
        while (j < nlen && e[j] == name[j])
            j++;
        if (j == nlen && e[nlen] == '=')
            return e + nlen + 1;
    }
    return 0;
}

#ifdef RUN
static int automatic(char **envp)
{
    /* The person's own switch: ~/.config/tulsi/run-anyway-automatically. */
    const char *cfg = getenv_(envp, "XDG_CONFIG_HOME");
    const char *base = (cfg && *cfg) ? cfg : getenv_(envp, "HOME");
    if (!base || !*base)
        return 0;
    char buf[1024];
    unsigned long pos = 0;
    for (const char *p = base; *p; p++) {
        if (pos + 1 >= sizeof(buf))
            return 0;
        buf[pos++] = *p;
    }
    const char *suffix = "/tulsi/run-anyway-automatically";
    for (const char *p = suffix; *p; p++) {
        if (pos + 1 >= sizeof(buf))
            return 0;
        buf[pos++] = *p;
    }
    buf[pos] = 0;
    /* access(F_OK) on the marker, access(X_OK) on tulsi-run */
    return sys3(33, (long)buf, 0, 0) == 0 && sys3(33, (long)RUN, 1, 0) == 0;
}
#endif

int stub_main(int *sp)
{
    int argc = sp[0];
    char **argv = (char **)(sp + 1);
    char **envp = argv + argc + 1;
    const char *exe = argc > 0 ? argv[0] : "";

    /* AT_EXECFN (31) in the auxv, like getauxval(AT_EXECFN) in the libc stub */
    char **aux = envp;
    while (*aux)
        aux++;
    aux++;
    unsigned long *auxv = (unsigned long *)aux;
    for (int i = 0; auxv[2 * i]; i++) {
        if (auxv[2 * i] == 31 && auxv[2 * i + 1])
            exe = (const char *)auxv[2 * i + 1];
    }
    if (!exe)
        exe = "";

#ifdef RUN
    if (automatic(envp)) {
        /* tulsi-run EXE ARGS…: the same arguments, environment and terminal. */
        char **nargv = __builtin_alloca(sizeof(char *) * (argc + 2));
        nargv[0] = RUN;
        nargv[1] = (char *)exe;
        for (int i = 1; i < argc; i++)
            nargv[i + 1] = argv[i];
        nargv[argc + 1] = 0;
        sys3(11, (long)RUN, (long)nargv, (long)envp);
        /* execve only returns on failure: fall through to the explanation */
    }
#endif

    const char *pre = "Could not start dynamically linked executable: ";
    sys3(4, 2, (long)pre, slen(pre));
    sys3(4, 2, (long)exe, slen(exe));
    sys3(4, 2, (long)"\n", 1);

    const char *disp = getenv_(envp, "DISPLAY");
    const char *way = getenv_(envp, "WAYLAND_DISPLAY");
    if ((disp && *disp) || (way && *way)) {
        long pid = sys3(2, 0, 0, 0); /* fork */
        if (pid == 0) {
            long fd = sys3(5, (long)"/dev/null", 2, 0); /* open(O_RDWR) */
            if (fd >= 0) {
                sys3(63, fd, 0, 0); /* dup2 */
                sys3(63, fd, 1, 0);
                sys3(63, fd, 2, 0);
                if (fd > 2)
                    sys3(6, fd, 0, 0); /* close */
            }
            char *a[] = { ADOPT, "--binary", (char *)exe, 0 };
            sys3(11, (long)ADOPT, (long)a, (long)envp);
            sys3(1, 127, 0, 0); /* _exit */
        }
    }
    return 127;
}

__asm__(".globl _start\n"
        "_start:\n"
        " mov %esp, %eax\n"
        " push %eax\n"
        " call stub_main\n"
        " mov %eax, %ebx\n"
        " mov $1, %eax\n"
        " int $0x80\n");
