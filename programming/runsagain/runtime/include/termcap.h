#ifndef OLD_TERMCAP_H
#define OLD_TERMCAP_H
extern char PC, *UP, *BC;
extern short ospeed;
int tgetent(char *, const char *);
int tgetnum(const char *);
int tgetflag(const char *);
char *tgetstr(const char *, char **);
char *tgoto(const char *, int, int);
int tputs(const char *, int, int (*)(int));
#endif
