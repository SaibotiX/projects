#ifndef OLD_STAT_H
#define OLD_STAT_H
#include_next <sys/stat.h>
int chmod(const char *, mode_t), fchmod(int, mode_t), mkfifo(const char *, mode_t);
mode_t umask(mode_t);
#ifndef S_IREAD
#define S_IREAD 0400
#define S_IWRITE 0200
#define S_IEXEC 0100
#endif
#endif
