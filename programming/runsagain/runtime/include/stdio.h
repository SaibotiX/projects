#ifndef OLD_STDIO_H
#define OLD_STDIO_H
/* Names that came into the library after 2005 and stand for something else in old texts. */
#define gets old_gets_is_missing
#define getline old_hidden_getline
#define getdelim old_hidden_getdelim
#define dprintf old_hidden_dprintf
#include_next <stdio.h>
#undef gets
#undef getline
#undef getdelim
#undef dprintf
char *gets(char *);
FILE *popen(const char *, const char *), *tmpfile(void);
int pclose(FILE *);
char *tmpnam(char *), *tempnam(const char *, const char *);
#define L_tmpnam 20
#define TMP_MAX 10000
#ifndef L_cuserid
#define L_cuserid 20
#define L_ctermid 20
#endif
#ifndef P_tmpdir
#define P_tmpdir "/tmp"
#endif
#endif
