#ifndef _SYS_WAIT_H
#define _SYS_WAIT_H
#include <sys/types.h>
union wait { int w_status; struct { unsigned int w_Termsig:7, w_Coredump:1, w_Retcode:8, w_Filler:16; } w_T; };
#define w_termsig w_T.w_Termsig
#define w_retcode w_T.w_Retcode
#define w_coredump w_T.w_Coredump
#define WNOHANG 1
#define WUNTRACED 2
#define WEXITSTATUS(s) (((s) & 0xff00) >> 8)
#define WTERMSIG(s) ((s) & 0x7f)
#define WSTOPSIG(s) WEXITSTATUS(s)
#define WIFEXITED(s) (!WTERMSIG(s))
#define WIFSTOPPED(s) (((s) & 0xff) == 0x7f)
#define WIFSIGNALED(s) (WTERMSIG(s) && !WIFSTOPPED(s))
#define WCOREDUMP(s) ((s) & 0x80)
pid_t wait(), waitpid(pid_t, int *, int);
#endif
