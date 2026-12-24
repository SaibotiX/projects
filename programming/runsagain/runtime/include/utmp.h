#ifndef OLD_UTMP_H
#define OLD_UTMP_H
#include <sys/types.h>
#define UTMP_FILE "/etc/utmp"
#define WTMP_FILE "/var/log/wtmp"
#define _PATH_UTMP UTMP_FILE
#define USER_PROCESS 7
#define UT_NAMESIZE 32
#define UT_LINESIZE 32
#define UT_HOSTSIZE 256
struct utmp { short ut_type; pid_t ut_pid; char ut_line[32], ut_id[4], ut_user[32], ut_host[256]; long ut_time; };
#define ut_name ut_user
struct utmp *getutent(void);
void setutent(void), endutent(void);
#endif
