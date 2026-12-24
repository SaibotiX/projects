/* Signals: delivered by the machine whenever the program asks it for something. */
#ifndef _SIGNAL_H
#define _SIGNAL_H
#include <sys/types.h>
#define SIGHUP 1
#define SIGINT 2
#define SIGQUIT 3
#define SIGILL 4
#define SIGTRAP 5
#define SIGABRT 6
#define SIGBUS 7
#define SIGFPE 8
#define SIGKILL 9
#define SIGUSR1 10
#define SIGSEGV 11
#define SIGUSR2 12
#define SIGPIPE 13
#define SIGALRM 14
#define SIGTERM 15
#define SIGSTKFLT 16
#define SIGCHLD 17
#define SIGCONT 18
#define SIGSTOP 19
#define SIGTSTP 20
#define SIGTTIN 21
#define SIGTTOU 22
#define SIGURG 23
#define SIGXCPU 24
#define SIGXFSZ 25
#define SIGVTALRM 26
#define SIGPROF 27
#define SIGWINCH 28
#define SIGIO 29
#define SIGPWR 30
#define SIGSYS 31
#define SIGIOT SIGABRT
#define SIGCLD SIGCHLD
#define SIGPOLL SIGIO
#define NSIG 32
#define _NSIG 32
typedef void (*__sighandler_t)(int);
typedef __sighandler_t sighandler_t, sig_t;
typedef int sig_atomic_t;
typedef unsigned int old_sigset_t;
#define sigset_t old_sigset_t
#define SIG_DFL ((__sighandler_t)0)
#define SIG_IGN ((__sighandler_t)1)
#define SIG_HOLD ((__sighandler_t)2)
#define SIG_ERR ((__sighandler_t)-1)
#define BADSIG SIG_ERR
typedef struct { int si_signo, si_errno, si_code; } siginfo_t;
struct sigaction {
	union { __sighandler_t sa_handler; void (*sa_sigaction)(int, siginfo_t *, void *); } old_h;
	sigset_t sa_mask;
	int sa_flags;
	void (*sa_restorer)(void);
};
#define sa_handler old_h.sa_handler
#define sa_sigaction old_h.sa_sigaction
#define SA_NOCLDSTOP 1
#define SA_NOCLDWAIT 2
#define SA_SIGINFO 4
#define SA_ONSTACK 0x08000000
#define SA_RESTART 0x10000000
#define SA_INTERRUPT 0
#define SA_NODEFER 0x40000000
#define SA_NOMASK SA_NODEFER
#define SA_RESETHAND 0x80000000
#define SA_ONESHOT SA_RESETHAND
struct sigvec { __sighandler_t sv_handler; int sv_mask, sv_flags; };
#define sv_onstack sv_flags
#define SV_INTERRUPT 2
#define SIG_BLOCK 0
#define SIG_UNBLOCK 1
#define SIG_SETMASK 2
#define sigmask(s) (1U << ((s) - 1))
__sighandler_t signal(int, __sighandler_t);
__sighandler_t sigset(int, __sighandler_t);
int sighold(int), sigrelse(int), sigignore(int);
int sigaction(int, const struct sigaction *, struct sigaction *);
int sigvec(int, struct sigvec *, struct sigvec *);
int sigprocmask(int, const sigset_t *, sigset_t *);
int sigsuspend(const sigset_t *), sigpending(sigset_t *);
int sigemptyset(sigset_t *), sigfillset(sigset_t *), sigaddset(sigset_t *, int), sigdelset(sigset_t *, int);
int sigismember(const sigset_t *, int);
int sigblock(int), sigsetmask(int), siginterrupt(int, int);
int kill(pid_t, int), killpg(int, int), raise(int);
void psignal(int, const char *);
#endif
