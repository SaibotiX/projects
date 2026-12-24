#ifndef OLD_SYS_TIME_H
#define OLD_SYS_TIME_H
#include_next <sys/time.h>
#include <time.h>
#include <sys/select.h>
#ifndef ITIMER_REAL
#define ITIMER_REAL 0
#define ITIMER_VIRTUAL 1
#define ITIMER_PROF 2
struct itimerval { struct timeval it_interval, it_value; };
#endif
int setitimer(int, const struct itimerval *, struct itimerval *), getitimer(int, struct itimerval *);
#endif
