#ifndef _SYS_PARAM_H
#define _SYS_PARAM_H
#include <limits.h>
#include <sys/types.h>
#include <signal.h>
#define MAXPATHLEN 1024
#define MAXHOSTNAMELEN 64
#define MAXNAMLEN 255
#define NBBY 8
#define NOFILE 64
#define NGROUPS 32
#define NCARGS 65536
#define DEV_BSIZE 512
#define BSIZE 1024
#ifndef HZ
#define HZ 60
#endif
#define BSD 199103
#define MIN(a, b) (((a) < (b)) ? (a) : (b))
#define MAX(a, b) (((a) > (b)) ? (a) : (b))
#define howmany(n, d) (((n) + ((d) - 1)) / (d))
#define roundup(n, d) (howmany(n, d) * (d))
#endif
