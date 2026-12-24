#ifndef OLD_FCNTL_H
#define OLD_FCNTL_H
#include_next <fcntl.h>
#define LOCK_SH 1
#define LOCK_EX 2
#define LOCK_NB 4
#define LOCK_UN 8
#define FNDELAY O_NONBLOCK
#define FAPPEND O_APPEND
#ifndef O_NDELAY
#define O_NDELAY O_NONBLOCK
#endif
int flock(int, int);
#ifndef F_SETLK
#define F_GETLK 5
#define F_SETLK 6
#define F_SETLKW 7
#define F_RDLCK 0
#define F_WRLCK 1
#define F_UNLCK 2
#endif
#ifndef F_DUPFD
#define F_DUPFD 0
#endif
int old_fcntl(int, int, ...);      /* a lock is always free: there is only one program */
#define fcntl old_fcntl
#endif
