/* curses: PDCurses 3.9 (public domain) with the names that older libraries had. */
#ifndef OLD_CURSES_H
#define OLD_CURSES_H
#include <stdio.h>
#include <stdarg.h>
#include <stddef.h>
#ifndef CURSES_LIBRARY
#define PDC_NCMOUSE
#endif
#include <pdcurses.h>
#define gettmode() ((void)0)
#include <sys/ioctl.h>          /* it did so then, and programs rely on it */
extern struct sgttyb _tty;
#define flushok(w, on) (OK)
#ifndef CURSES_LIBRARY
#undef box                      /* with letters of its own a frame has them in its corners too */
#define box(w, v, h) ((v) && (h) ? wborder(w, v, v, h, h, h, h, h, h) : wborder(w, v, v, h, h, 0, 0, 0, 0))
#endif
int _putchar(int);
int tputs(const char *, int, int (*)(int));
int tgetent(char *, const char *);
int tgetnum(const char *);
int tgetflag(const char *);
char *tgetstr(const char *, char **);
char *tgoto(const char *, int, int);
char *tigetstr(const char *);
int tigetnum(const char *);
int tigetflag(const char *);
int setupterm(const char *, int, int *);
char *tparm(const char *, ...);
int putp(const char *);
#endif
