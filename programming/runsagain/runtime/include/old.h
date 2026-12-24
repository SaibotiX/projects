/* Read before every old text: names that the compiler of those days defined by itself. */
#ifndef OLD_H
#define OLD_H
#ifndef unix
#define unix 1
#endif
#define __unix 1
#define __unix__ 1
#include <limits.h>
#ifdef OLD_INCLUDES             /* for texts that lack them: the script tries it */
#include <sys/types.h>
#include <sys/stat.h>
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <locale.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>
extern int sys_nerr;
extern char *sys_errlist[];
#endif
#include <sys/cdefs.h>           /* there every header of the system began with it */
#endif
