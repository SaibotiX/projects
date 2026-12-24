#ifndef OLD_UNISTD_H
#define OLD_UNISTD_H
#include_next <unistd.h>
#include <sys/types.h>
int pipe(int *), dup(int), dup2(int, int), chown(const char *, uid_t, gid_t), fchown(int, uid_t, gid_t);
int fchdir(int), pause(void), fork(void), vfork(void), nice(int), setpgrp(), getpgrp(void), setsid(void);
int execl(const char *, const char *, ...), execlp(const char *, const char *, ...);
int execle(const char *, const char *, ...), execv(const char *, char *const *);
int execvp(const char *, char *const *), execve(const char *, char *const *, char *const *);
unsigned alarm(unsigned);
unsigned ualarm(unsigned, unsigned);
pid_t getpid(void), getppid(void);
uid_t getuid(void), geteuid(void);
gid_t getgid(void), getegid(void);
int setuid(uid_t), setgid(gid_t), seteuid(uid_t), setegid(gid_t), setreuid(uid_t, uid_t), setregid(gid_t, gid_t);
int getgroups(int, gid_t *), gethostname(char *, size_t), lockf(int, int, off_t);
char *ttyname(int), *getlogin(void), *cuserid(char *), *ctermid(char *), *getpass(const char *), *getwd(char *);
void sync(void);
#define F_ULOCK 0
#define F_LOCK 1
#define F_TLOCK 2
#define F_TEST 3
#endif
