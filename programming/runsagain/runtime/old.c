/* What Unix gave a program and WebAssembly does not: terminal modes, signals, timers, users,
   processes (there are none), and a few old functions. The machine (web/machine.js) does the rest. */

#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <poll.h>
#include <pwd.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/timeb.h>
#include <sys/times.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>
#include <utmp.h>

#define HOST(name) __attribute__((import_module("old"), import_name(name)))
#define FOR_HOST(name) __attribute__((export_name(name)))

HOST("tty") extern void host_tty(int iflag, int oflag, int lflag, int min, int tenths);
HOST("key") extern int host_key(int ms);            /* 1 there is input, 0 time is up, -1 a signal came */
HOST("waiting") extern int host_waiting(void);      /* bytes that can be read at once */
HOST("sleep") extern int host_sleep(int ms);        /* milliseconds left if a signal came */
HOST("timer") extern int host_timer(int ms, int again);
HOST("size") extern int host_size(void);
HOST("call") extern int host_call(void *function, int argument);    /* whatever its real type is */
HOST("push") extern void host_push(int c);

/* ---- signals */

static void *handler[NSIG];
static unsigned blocked, pending, breaks, flags[NSIG];

FOR_HOST("old_deliver") int old_deliver(int s)
{
	void *h = handler[s];
	unsigned before = blocked;

	if (blocked & sigmask(s)) {
		pending |= sigmask(s);
		return 0;
	}
	if (h == (void *)SIG_IGN)
		return 0;
	if (h == (void *)SIG_DFL) {
		if (s == SIGCHLD || s == SIGWINCH || s == SIGCONT || s == SIGURG || s == SIGTSTP)
			return 0;
		_Exit(128 + s);
	}
	if (flags[s] & SA_RESETHAND)
		handler[s] = 0;
	else if (!(flags[s] & SA_NODEFER))
		blocked |= sigmask(s);
	host_call(h, s);
	blocked = before;
	return (breaks & sigmask(s)) != 0;
}

FOR_HOST("old_flush") void old_flush(void)
{
	fflush(stdout);
}

static void unblock(unsigned mask)
{
	blocked = mask;
	for (int s = 1; s < NSIG; s++)
		if ((pending & sigmask(s)) && !(blocked & sigmask(s))) {
			pending &= ~sigmask(s);
			old_deliver(s);
		}
}

__sighandler_t signal(int s, __sighandler_t f)
{
	void *old;
	if (s < 1 || s >= NSIG) {
		errno = EINVAL;
		return SIG_ERR;
	}
	old = handler[s];
	handler[s] = (void *)f;
	flags[s] = 0;
	breaks &= ~sigmask(s);
	blocked &= ~sigmask(s);         /* programs leave a handler with longjmp and set it again */
	return (__sighandler_t)old;
}
__sighandler_t sigset(int s, __sighandler_t f) { return signal(s, f); }
int sighold(int s) { blocked |= sigmask(s); return 0; }
int sigrelse(int s) { unblock(blocked & ~sigmask(s)); return 0; }
int sigignore(int s) { signal(s, SIG_IGN); return 0; }
int siginterrupt(int s, int on) { if (on) breaks |= sigmask(s); else breaks &= ~sigmask(s); return 0; }
int sigblock(int m) { int old = blocked; blocked |= m; return old; }
int sigsetmask(int m) { int old = blocked; unblock(m); return old; }

int sigaction(int s, const struct sigaction *new, struct sigaction *old)
{
	if (s < 1 || s >= NSIG) {
		errno = EINVAL;
		return -1;
	}
	if (old) {
		memset(old, 0, sizeof *old);
		old->sa_handler = (__sighandler_t)handler[s];
		old->sa_flags = flags[s];
	}
	if (new) {
		handler[s] = (void *)new->sa_handler;
		flags[s] = new->sa_flags;
		siginterrupt(s, !(new->sa_flags & SA_RESTART));
	}
	return 0;
}
int sigvec(int s, struct sigvec *new, struct sigvec *old)
{
	if (old) {
		memset(old, 0, sizeof *old);
		old->sv_handler = (__sighandler_t)handler[s];
	}
	if (new) {
		signal(s, new->sv_handler);
		siginterrupt(s, new->sv_flags & SV_INTERRUPT);
	}
	return 0;
}
int sigprocmask(int how, const sigset_t *new, sigset_t *old)
{
	if (old)
		*old = blocked;
	if (new)
		unblock(how == SIG_BLOCK ? blocked | *new : how == SIG_UNBLOCK ? blocked & ~*new : *new);
	return 0;
}
int sigemptyset(sigset_t *s) { *s = 0; return 0; }
int sigfillset(sigset_t *s) { *s = ~0U; return 0; }
int sigaddset(sigset_t *s, int n) { *s |= sigmask(n); return 0; }
int sigdelset(sigset_t *s, int n) { *s &= ~sigmask(n); return 0; }
int sigismember(const sigset_t *s, int n) { return (*s & sigmask(n)) != 0; }
int sigpending(sigset_t *s) { *s = pending; return 0; }

int pause(void)
{
	while (host_sleep(1000000) == 0)
		;
	errno = EINTR;
	return -1;
}
int sigsuspend(const sigset_t *m)
{
	unsigned old = blocked, had = pending & ~*m;
	unblock(*m);
	if (!had)
		pause();
	unblock(old);
	errno = EINTR;
	return -1;
}
int sigpause(int m) { sigset_t s = m; return sigsuspend(&s); }
int raise(int s) { old_deliver(s); return 0; }
int kill(pid_t p, int s)
{
	if (p != getpid() && p != 0) {
		errno = ESRCH;
		return -1;
	}
	return s ? raise(s) : 0;
}
int killpg(int p, int s) { return kill(0, s); }
void psignal(int s, const char *t) { fprintf(stderr, "%s: signal %d\n", t, s); }

/* ---- time */

unsigned alarm(unsigned s) { return (host_timer(s * 1000, 0) + 999) / 1000; }
unsigned ualarm(unsigned us, unsigned again) { return host_timer((us + 999) / 1000, (again + 999) / 1000) * 1000; }

int setitimer(int which, const struct itimerval *new, struct itimerval *old)
{
	int left, again = new->it_interval.tv_sec * 1000 + (new->it_interval.tv_usec + 999) / 1000;
	if (which != ITIMER_REAL) {
		errno = EINVAL;
		return -1;
	}
	left = host_timer(new->it_value.tv_sec * 1000 + (new->it_value.tv_usec + 999) / 1000, again);
	if (old) {
		memset(old, 0, sizeof *old);
		old->it_value.tv_sec = left / 1000;
		old->it_value.tv_usec = left % 1000 * 1000;
	}
	return 0;
}
int getitimer(int which, struct itimerval *now) { memset(now, 0, sizeof *now); return 0; }

unsigned sleep(unsigned s) { return (host_sleep(s * 1000) + 999) / 1000; }
int usleep(unsigned us)
{
	static unsigned rest;           /* pieces of a millisecond add up */
	rest += us;
	int ms = rest / 1000;
	rest %= 1000;
	if (ms)
		host_sleep(ms);
	return 0;
}
int nanosleep(const struct timespec *t, struct timespec *left)
{
	int n = host_sleep(t->tv_sec * 1000 + (t->tv_nsec + 999999) / 1000000);
	if (left) {
		left->tv_sec = n / 1000;
		left->tv_nsec = n % 1000 * 1000000;
	}
	if (n)
		errno = EINTR;
	return n ? -1 : 0;
}
static long long since_start(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1000000LL + t.tv_nsec / 1000;
}
clock_t clock(void) { return since_start() * (CLOCKS_PER_SEC / 1000000); }
clock_t times(struct tms *t)
{
	clock_t n = since_start() * HZ / 1000000;
	if (t)
		t->tms_utime = n, t->tms_stime = t->tms_cutime = t->tms_cstime = 0;
	return n;
}
int getrusage(int who, struct rusage *r)
{
	long long n = since_start();
	memset(r, 0, sizeof *r);
	r->ru_utime.tv_sec = n / 1000000;
	r->ru_utime.tv_usec = n % 1000000;
	return 0;
}
int ftime(struct timeb *b)
{
	struct timeval t;
	gettimeofday(&t, 0);
	b->time = t.tv_sec;
	b->millitm = t.tv_usec / 1000;
	b->timezone = b->dstflag = 0;
	return 0;
}
int getrlimit(int w, struct rlimit *r) { r->rlim_cur = r->rlim_max = w == RLIMIT_NOFILE ? 64 : RLIM_INFINITY; return 0; }
int setrlimit(int w, const struct rlimit *r) { return 0; }
int getpriority(int a, int b) { return 0; }
int setpriority(int a, int b, int c) { return 0; }
int nice(int n) { return 0; }

/* ---- terminal */

static struct termios tty = {
	.c_iflag = ICRNL | IXON, .c_oflag = OPOST | ONLCR, .c_cflag = CS8 | CREAD | B9600,
	.c_lflag = ISIG | ICANON | ECHO | ECHOE | ECHOK,
	.c_cc = { [VINTR] = 3, [VQUIT] = 28, [VERASE] = 127, [VKILL] = 21, [VEOF] = 4, [VMIN] = 1 },
};
static int local_mode;

static int not_tty(int fd)
{
	if (isatty(fd))
		return 0;
	errno = ENOTTY;
	return 1;
}
int tcgetattr(int fd, struct termios *t)
{
	if (not_tty(fd))
		return -1;
	*t = tty;
	return 0;
}
int tcsetattr(int fd, int when, const struct termios *t)
{
	if (not_tty(fd))
		return -1;
	if (when == TCSAFLUSH)
		tcflush(fd, TCIFLUSH);
	tty = *t;
	host_tty(tty.c_iflag, tty.c_oflag, tty.c_lflag, tty.c_cc[VMIN], tty.c_cc[VTIME]);
	return 0;
}
int tcflush(int fd, int what)
{
	int c = fcntl(0, F_GETFL);
	char skip[64];
	if (what != TCOFLUSH && isatty(0)) {
		fcntl(0, F_SETFL, c | O_NONBLOCK);
		while (host_waiting() > 0 && read(0, skip, sizeof skip) > 0)
			;
		fcntl(0, F_SETFL, c);
	}
	return 0;
}
int tcdrain(int fd) { return 0; }
int tcflow(int fd, int a) { return 0; }
int tcsendbreak(int fd, int n) { return 0; }
speed_t cfgetospeed(const struct termios *t) { return B9600; }
speed_t cfgetispeed(const struct termios *t) { return B9600; }
int cfsetospeed(struct termios *t, speed_t s) { return 0; }
int cfsetispeed(struct termios *t, speed_t s) { return 0; }
void cfmakeraw(struct termios *t)
{
	t->c_iflag &= ~(IGNBRK | BRKINT | PARMRK | ISTRIP | INLCR | IGNCR | ICRNL | IXON);
	t->c_oflag &= ~OPOST;
	t->c_lflag &= ~(ECHO | ECHONL | ICANON | ISIG | IEXTEN);
	t->c_cc[VMIN] = 1;
	t->c_cc[VTIME] = 0;
}

int gtty(int fd, struct sgttyb *g)
{
	if (not_tty(fd))
		return -1;
	g->sg_ispeed = g->sg_ospeed = B9600;
	g->sg_erase = tty.c_cc[VERASE];
	g->sg_kill = tty.c_cc[VKILL];
	g->sg_flags = ((tty.c_lflag & ECHO) ? 010 : 0) | ((tty.c_oflag & ONLCR) ? CRMOD : 0) |
		(tty.c_lflag & ICANON ? 0 : tty.c_lflag & ISIG ? CBREAK : RAW) | ANYP;
	return 0;
}
int stty(int fd, const struct sgttyb *g)
{
	struct termios t = tty;
	int f = g->sg_flags;
	t.c_cc[VERASE] = g->sg_erase;
	t.c_cc[VKILL] = g->sg_kill;
	t.c_cc[VMIN] = 1;
	t.c_cc[VTIME] = 0;
	t.c_lflag = (f & 010 ? ECHO | ECHOE | ECHOK : 0) | (f & RAW ? 0 : f & CBREAK ? ISIG : ISIG | ICANON);
	t.c_iflag = f & CRMOD ? ICRNL : 0;
	t.c_oflag = f & RAW ? 0 : OPOST | (f & CRMOD ? ONLCR : 0);
	return tcsetattr(fd, TCSANOW, &t);
}

int ioctl(int fd, int what, ...)
{
	va_list ap;
	void *p;
	va_start(ap, what);
	p = va_arg(ap, void *);
	va_end(ap);
	if (what == FIONREAD) {
		*(int *)p = fd == 0 ? host_waiting() : 0;
		return 0;
	}
	if (what == FIOCLEX || what == FIONCLEX)
		return 0;
	if (what == FIONBIO) {
		int f = fcntl(fd, F_GETFL);
		return fcntl(fd, F_SETFL, *(int *)p ? f | O_NONBLOCK : f & ~O_NONBLOCK);
	}
	if (not_tty(fd))
		return -1;
	switch (what) {
	case TIOCGWINSZ: {
		int s = host_size();
		struct winsize *w = p;
		memset(w, 0, sizeof *w);
		w->ws_col = s >> 16;
		w->ws_row = s & 0xffff;
		return 0;
	}
	case TIOCGETP: return gtty(fd, p);
	case TIOCSETP: tcflush(fd, TCIFLUSH);           /* fall through */
	case TIOCSETN: return stty(fd, p);
	case TCGETS: return tcgetattr(fd, p);
	case TCSETS: case TCSETSW: return tcsetattr(fd, TCSANOW, p);
	case TCSETSF: return tcsetattr(fd, TCSAFLUSH, p);
	case TCGETA: {
		struct termio *t = p;
		t->c_iflag = tty.c_iflag, t->c_oflag = tty.c_oflag;
		t->c_cflag = tty.c_cflag, t->c_lflag = tty.c_lflag;
		t->c_line = 0;
		memcpy(t->c_cc, tty.c_cc, 8);
		if (!(tty.c_lflag & ICANON))
			t->c_cc[4] = tty.c_cc[VMIN], t->c_cc[5] = tty.c_cc[VTIME];
		return 0;
	}
	case TCSETA: case TCSETAW: case TCSETAF: {
		struct termio *t = p;
		struct termios n = tty;
		n.c_iflag = t->c_iflag, n.c_oflag = t->c_oflag;
		n.c_cflag = t->c_cflag, n.c_lflag = t->c_lflag;
		memcpy(n.c_cc, t->c_cc, 4);
		if (!(n.c_lflag & ICANON))
			n.c_cc[VMIN] = t->c_cc[4], n.c_cc[VTIME] = t->c_cc[5];
		return tcsetattr(fd, what == TCSETAF ? TCSAFLUSH : TCSANOW, &n);
	}
	case TCFLSH: case TIOCFLUSH: return tcflush(fd, TCIFLUSH);
	case TIOCGETC: *(struct tchars *)p = (struct tchars){ 3, 28, 17, 19, 4, -1 }; return 0;
	case TIOCGLTC: *(struct ltchars *)p = (struct ltchars){ 26, 25, 18, 15, 23, 22 }; return 0;
	case TIOCSETC: case TIOCSLTC: case TIOCSETD: case TIOCEXCL: case TIOCNXCL: case TIOCSPGRP: case TCXONC:
	case TCSBRK: case TIOCSWINSZ: case TIOCNOTTY:
		return 0;
	case TIOCSTI: host_push(*(char *)p); return 0;
	case TIOCGETD: *(int *)p = NTTYDISC; return 0;
	case TIOCGPGRP: *(int *)p = getpid(); return 0;
	case TIOCOUTQ: *(int *)p = 0; return 0;
	case TIOCLGET: *(int *)p = local_mode; return 0;
	case TIOCLSET: local_mode = *(int *)p; return 0;
	case TIOCLBIS: local_mode |= *(int *)p; return 0;
	case TIOCLBIC: local_mode &= ~*(int *)p; return 0;
	}
	errno = EINVAL;
	return -1;
}

int select(int n, fd_set *r, fd_set *w, fd_set *e, struct timeval *t)
{
	int keys = n > 0 && r && FD_ISSET(0, r), ready = 0, k, words = ((n = n > 256 ? 256 : n) + 31) / 32;
	int ms = !t ? -1 : t->tv_sec > 1000000 ? 1000000000 : t->tv_sec * 1000 + (t->tv_usec + 999) / 1000;
	for (int i = 0; e && i < words; i++)    /* only as many words as n says: some programs give one int */
		e->fds_bits[i] = 0;
	for (int i = 0; i < n; i++)
		ready += (w && FD_ISSET(i, w)) + (i && r && FD_ISSET(i, r));
	if (ready)
		ms = 0;
	if (keys) {
		k = isatty(0) ? host_key(ms) : 1;
		if (k > 0)
			ready++;
		else if (!k)
			FD_CLR(0, r);
	} else
		k = ms && host_sleep(ms < 0 ? 1000000000 : ms) ? -1 : 0;
	if (k < 0)
		errno = EINTR;
	return k < 0 ? -1 : ready;
}
int poll(struct pollfd *p, nfds_t n, int ms)
{
	int ready = 0, keys = -1;
	for (int i = 0; i < n; i++) {
		p[i].revents = 0;
		if (p[i].fd == 0 && (p[i].events & POLLIN))
			keys = i;
		else if (p[i].fd >= 0 && (p[i].revents = p[i].events & (POLLIN | POLLOUT)))
			ready++;
	}
	if (keys >= 0) {
		int k = isatty(0) ? host_key(ready ? 0 : ms) : 1;
		if (k < 0) {
			errno = EINTR;
			return -1;
		}
		if (k > 0)
			p[keys].revents = POLLIN, ready++;
	} else if (!ready && ms)
		host_sleep(ms < 0 ? 1000000000 : ms);
	return ready;
}

/* ---- who and where */

static struct passwd you = { "you", "", 1000, 1000, "You", "/home/you", "/bin/sh" };
static struct group users = { "users", "", 1000, 0 };
static int given;

pid_t getpid(void)
{
	static int pid;
	if (!pid) {
		unsigned short r;
		getentropy(&r, sizeof r);
		pid = 300 + r % 30000;
	}
	return pid;
}
pid_t getppid(void) { return 1; }
int getpgrp(void) { return getpid(); }
int setpgrp() { return 0; }
int setsid(void) { return getpid(); }
uid_t getuid(void) { return 1000; }
uid_t geteuid(void) { return 1000; }
gid_t getgid(void) { return 1000; }
gid_t getegid(void) { return 1000; }
int setuid(uid_t u) { return 0; }
int setgid(gid_t g) { return 0; }
int seteuid(uid_t u) { return 0; }
int setegid(gid_t g) { return 0; }
int setreuid(uid_t a, uid_t b) { return 0; }
int setregid(gid_t a, gid_t b) { return 0; }
int getgroups(int n, gid_t *g) { return 0; }
struct passwd *getpwuid(uid_t u) { return u == 1000 ? &you : 0; }
struct passwd *getpwnam(const char *n) { return strcmp(n, "you") ? 0 : &you; }
struct passwd *getpwent(void) { return given++ ? 0 : &you; }
void setpwent(void) { given = 0; }
void endpwent(void) { given = 0; }
struct group *getgrgid(gid_t g) { return g == 1000 ? &users : 0; }
struct group *getgrnam(const char *n) { return strcmp(n, "users") ? 0 : &users; }
char *getlogin(void) { return "you"; }
char *cuserid(char *s) { return s ? strcpy(s, "you") : "you"; }
char *ctermid(char *s) { return s ? strcpy(s, "/dev/tty") : "/dev/tty"; }
char *ttyname(int fd) { return isatty(fd) ? "/dev/tty" : 0; }
int gethostname(char *s, size_t n) { snprintf(s, n, "again"); return 0; }
struct utmp *getutent(void) { return 0; }
void setutent(void) {}
void endutent(void) {}
char *getwd(char *s) { return getcwd(s, 1024); }
char *getpass(const char *prompt)
{
	static char line[130];
	struct termios old = tty, quiet = tty;
	fputs(prompt, stderr);
	quiet.c_lflag &= ~ECHO;
	tcsetattr(0, TCSANOW, &quiet);
	if (!fgets(line, sizeof line, stdin))
		*line = 0;
	line[strcspn(line, "\n")] = 0;
	tcsetattr(0, TCSANOW, &old);
	fputs("\n", stderr);
	return line;
}

/* ---- processes: there is only this one */

static int none(void) { errno = EAGAIN; return -1; }
static int nowhere(void) { errno = ENOENT; return -1; }
int fork(void) { return none(); }
int vfork(void) { return none(); }
int pipe(int *p) { return none(); }
int dup(int fd) { return none(); }
int dup2(int a, int b) { return a == b ? b : none(); }
pid_t wait() { errno = ECHILD; return -1; }
pid_t waitpid(pid_t p, int *s, int o) { errno = ECHILD; return -1; }
FILE *popen(const char *c, const char *m)
{
	if (*m == 'w' && (strstr(c, "more") || strstr(c, "less") || strstr(c, "cat")))
		return fopen("/dev/tty", "w");
	none();
	return 0;
}
int pclose(FILE *f) { return fclose(f); }
int execl(const char *p, const char *a, ...) { return nowhere(); }
int execlp(const char *p, const char *a, ...) { return nowhere(); }
int execle(const char *p, const char *a, ...) { return nowhere(); }
int execv(const char *p, char *const *a) { return nowhere(); }
int execvp(const char *p, char *const *a) { return nowhere(); }
int execve(const char *p, char *const *a, char *const *e) { return nowhere(); }

/* What programs ask a shell for: to clear the screen, to set the terminal, and to show a long text. */
static int show(const char *files)
{
	char name[200], line[400];
	struct termios old = tty, single = tty;
	int n, rows = 0, c = 0, s = isatty(1) ? host_size() & 0xffff : 24;
	single.c_lflag &= ~(ICANON | ECHO);
	single.c_cc[VMIN] = 1;
	for (; c != 'q' && sscanf(files, "%199s%n", name, &n) == 1; files += n) {
		FILE *f = *name == '-' ? 0 : fopen(name, "r");
		while (f && c != 'q' && fgets(line, sizeof line, f)) {
			fputs(line, stdout);
			if (++rows < s - 1 || !isatty(0))
				continue;
			fputs("\33[7m--More--\33[m", stdout);
			fflush(stdout);
			tcsetattr(0, TCSANOW, &single);
			c = getchar();
			tcsetattr(0, TCSANOW, &old);
			fputs("\r\33[K", stdout);
			rows = c == '\n' ? s - 2 : 0;
		}
		if (f)
			fclose(f);
	}
	fflush(stdout);
	return 0;
}
int system(const char *c)
{
	char word[32];
	struct termios t = tty;
	int n;
	if (!c)
		return 0;
	fflush(stdout);
	while (*c == ' ')
		c++;
	if (!strncmp(c, "exec ", 5))
		c += 5;
	if (!strncmp(c, "/bin/", 5))
		c += 5;
	if (!strncmp(c, "/usr/bin/", 9))
		c += 9;
	if (!strncmp(c, "clear", 5) || !strncmp(c, "tput clear", 10)) {
		write(1, "\33[H\33[2J", 7);
		return 0;
	}
	if (!strncmp(c, "more ", 5) || !strncmp(c, "less ", 5) || !strncmp(c, "page ", 5))
		return show(c + 5);
	if (!strncmp(c, "cat ", 4))
		return show(c + 4);
	if (strncmp(c, "stty ", 5))
		return 127 << 8;
	for (c += 5; sscanf(c, "%31s%n", word, &n) == 1; c += n) {
		int off = *word == '-';
		char *w = word + off;
		if (!strcmp(w, "echo"))
			t.c_lflag = off ? t.c_lflag & ~ECHO : t.c_lflag | ECHO;
		else if (!strcmp(w, "raw") && !off)
			cfmakeraw(&t);
		else if (!strcmp(w, "cbreak") || !strcmp(w, "icanon"))
			t.c_lflag = (off ^ (*w == 'c')) ? t.c_lflag & ~ICANON : t.c_lflag | ICANON;
		else if (!strcmp(w, "sane") || !strcmp(w, "raw") || !strcmp(w, "cooked")) {
			t.c_iflag = ICRNL | IXON, t.c_oflag = OPOST | ONLCR;
			t.c_lflag = ISIG | ICANON | ECHO | ECHOE | ECHOK;
		} else if (*w == '>' || *w == '<')
			break;
	}
	tcsetattr(0, TCSANOW, &t);
	return 0;
}

/* ---- complaints */

extern char *__progname;
static void complain(int code, const char *f, va_list ap)
{
	int e = errno;
	fflush(stdout);
	fprintf(stderr, "%s: ", __progname);
	if (f)
		vfprintf(stderr, f, ap);
	if (code)
		fprintf(stderr, "%s%s", f ? ": " : "", strerror(e));
	fputc('\n', stderr);
}
#define COMPLAINT(name, first, with_error, then) \
	void v##name first { complain(with_error, f, ap); then; }
COMPLAINT(warn, (const char *f, va_list ap), 1, )
COMPLAINT(warnx, (const char *f, va_list ap), 0, )
COMPLAINT(err, (int code, const char *f, va_list ap), 1, exit(code))
COMPLAINT(errx, (int code, const char *f, va_list ap), 0, exit(code))
void warn(const char *f, ...) { va_list ap; va_start(ap, f); vwarn(f, ap); va_end(ap); }
void warnx(const char *f, ...) { va_list ap; va_start(ap, f); vwarnx(f, ap); va_end(ap); }
void err(int code, const char *f, ...) { va_list ap; va_start(ap, f); verr(code, f, ap); }
void errx(int code, const char *f, ...) { va_list ap; va_start(ap, f); verrx(code, f, ap); }

/* ---- files */

/* Old programs write open(name, 2). The numbers of this library are others, so small ones are the old ones. */
int __wasilibc_open_nomode(const char *, int);
int open(const char *name, int how, ...)
{
	if (!(how & (O_RDONLY | O_WRONLY)))
		how = ((how & 3) == 0 ? O_RDONLY : (how & 3) == 1 ? O_WRONLY : O_RDWR) | (how & 0100 ? O_CREAT : 0) |
			(how & 0200 ? O_EXCL : 0) | (how & 01000 ? O_TRUNC : 0) | (how & 02000 ? O_APPEND : 0) | (how & (O_CREAT | O_EXCL | O_TRUNC));
	return __wasilibc_open_nomode(name, how);
}

#undef fcntl
int fcntl(int, int, ...);
int old_fcntl(int fd, int what, ...)
{
	va_list ap;
	long more;
	va_start(ap, what);
	more = va_arg(ap, long);
	va_end(ap);
	if (what == F_SETLK || what == F_SETLKW)
		return 0;
	if (what == F_GETLK) {
		((struct flock *)more)->l_type = F_UNLCK;
		return 0;
	}
	return fcntl(fd, what, more);
}
static int umask_is = 022;
mode_t umask(mode_t m) { int old = umask_is; umask_is = m & 0777; return old; }
int chmod(const char *p, mode_t m) { return access(p, F_OK); }
int fchmod(int fd, mode_t m) { return 0; }
int chown(const char *p, uid_t u, gid_t g) { return access(p, F_OK); }
int fchown(int fd, uid_t u, gid_t g) { return 0; }
int fchdir(int fd) { return none(); }
int mkfifo(const char *p, mode_t m) { return none(); }
int flock(int fd, int how) { return 0; }
int lockf(int fd, int how, off_t n) { return 0; }
void sync(void) {}

void *mmap(void *at, size_t n, int how, int kind, int fd, off_t from)
{
	char *p = calloc(1, n + 1);
	size_t got = 0;
	ssize_t k;
	if (!p)
		return (void *)-1;
	while (!(kind & 32) && got < n && (k = pread(fd, p + got, n - got, from + got)) > 0)
		got += k;
	return p;
}
int munmap(void *p, size_t n) { free(p); return 0; }
int msync(void *p, size_t n, int how) { return 0; }
int madvise(void *p, size_t n, int how) { return 0; }
int mprotect(void *p, size_t n, int how) { return 0; }
void cfree(void *p) { free(p); }

char *mktemp(char *s)
{
	static int n;
	int i = ++n;
	for (char *p = s + strlen(s); p > s && p[-1] == 'X'; i /= 26)
		*--p = 'a' + i % 26;
	return s;
}
int mkstemp(char *s) { mktemp(s); return open(s, O_RDWR | O_CREAT | O_TRUNC, 0600); }
char *tmpnam(char *s)
{
	static char own[L_tmpnam];
	return mktemp(strcpy(s ? s : own, "/tmp/tXXXXXX"));
}
char *tempnam(const char *d, const char *p) { return strdup(tmpnam(0)); }
FILE *tmpfile(void) { return fopen(tmpnam(0), "w+"); }

char *gets(char *s)
{
	char *p = s;
	int c;
	while ((c = getchar()) != EOF && c != '\n')
		*p++ = c;
	*p = 0;
	return c == EOF && p == s ? 0 : s;
}

/* ---- the end, and the beginning */

static void *last_words[32];
static int words;
int old_atexit(void *f)
{
	if (words == 32)
		return -1;
	last_words[words++] = f;
	return 0;
}
__attribute__((destructor)) static void say_last(void)
{
	while (words)
		host_call(last_words[--words], 0);
}
__attribute__((constructor)) static void at_home(void)
{
	chdir("/home/you");
}

/* ---- which functions were reached: the compiler counts in one byte for each */

extern char __start___sancov_cntrs[] __attribute__((weak, visibility("hidden")));
extern char __stop___sancov_cntrs[] __attribute__((weak, visibility("hidden")));
extern char __start___sancov_pcs[] __attribute__((weak, visibility("hidden")));

FOR_HOST("old_reached") int old_reached(int what)
{
	return (int)(what == 0 ? __start___sancov_cntrs : what == 1 ? __stop___sancov_cntrs : __start___sancov_pcs);
}
void __sanitizer_cov_8bit_counters_init(char *a, char *b) {}
void __sanitizer_cov_pcs_init(const int *a, const int *b) {}
