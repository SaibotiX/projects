#ifndef OLD_STDLIB_H
#define OLD_STDLIB_H
#define exit old_hidden_exit
#ifdef OLD_MALLOC               /* for texts that say "char *malloc()", as it was before 1989 */
#define malloc old_hidden_malloc
#define calloc old_hidden_calloc
#define realloc old_hidden_realloc
#endif
#include_next <stdlib.h>
#undef exit
#define exit old_between_exit   /* many call it without a number: build.py puts a step between */
void exit();
#ifdef OLD_MALLOC
#undef malloc
#undef calloc
#undef realloc
char *malloc(), *calloc(), *realloc();
#endif
int system(const char *);
char *mktemp(char *);
int mkstemp(char *);
int old_atexit(void *);
#define atexit(f) old_atexit((void *)(f))
#endif
