/* One terminal, asked for by its termcap or terminfo names: what web/terminal.js understands. */

#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>

__attribute__((import_module("old"), import_name("call"))) extern int host_call(void *function, int argument);


static const struct { char cap[3], *info, *text; } strings[] = {
	{"cl", "clear", "\33[H\33[2J"}, {"cm", "cup", "\33[%i%d;%dH"}, {"ho", "home", "\33[H"},
	{"ce", "el", "\33[K"}, {"cd", "ed", "\33[J"}, {"cb", "el1", "\33[1K"}, {"up", "cuu1", "\33[A"},
	{"do", "cud1", "\n"}, {"le", "cub1", "\b"}, {"bc", "", "\b"}, {"nd", "cuf1", "\33[C"}, {"cr", "cr", "\r"},
	{"nl", "nel", "\n"}, {"ta", "ht", "\t"}, {"bl", "bel", "\a"}, {"sf", "ind", "\n"}, {"sr", "ri", "\33M"},
	{"al", "il1", "\33[L"}, {"dl", "dl1", "\33[M"}, {"dc", "dch1", "\33[P"}, {"ic", "ich1", "\33[@"},
	{"cs", "csr", "\33[%i%d;%dr"}, {"so", "smso", "\33[7m"}, {"se", "rmso", "\33[27m"}, {"us", "smul", "\33[4m"},
	{"ue", "rmul", "\33[24m"}, {"md", "bold", "\33[1m"}, {"mr", "rev", "\33[7m"}, {"mb", "blink", "\33[5m"},
	{"mh", "dim", "\33[2m"}, {"me", "sgr0", "\33[m"}, {"ti", "smcup", "\33[?1049h"}, {"te", "rmcup", "\33[?1049l"},
	{"vi", "civis", "\33[?25l"}, {"ve", "cnorm", "\33[?25h"}, {"vs", "cvvis", "\33[?25h"},
	{"ku", "kcuu1", "\33[A"}, {"kd", "kcud1", "\33[B"}, {"kr", "kcuf1", "\33[C"}, {"kl", "kcub1", "\33[D"},
	{"kh", "khome", "\33[H"}, {"kb", "kbs", "\177"}, {"sc", "sc", "\0337"}, {"rc", "rc", "\0338"},
	{"as", "smacs", "\33(0"}, {"ae", "rmacs", "\33(B"}, {"AF", "setaf", "\33[3%dm"}, {"AB", "setab", "\33[4%dm"},
};
static const struct { char cap[3], *info; int value; } numbers[] = {
	{"co", "cols", 80}, {"li", "lines", 24}, {"Co", "colors", 8}, {"pa", "pairs", 64},
};
static const char flags[][3] = {"am", "bs", "pt", "km", "mi", "ms", "xn", ""};

static const char *find(const char *name, int info)
{
	for (unsigned i = 0; i < sizeof strings / sizeof *strings; i++)
		if (info ? !strcmp(name, strings[i].info) : !strncmp(name, strings[i].cap, 2))
			return strings[i].text;
	return 0;
}
static int number(const char *name, int info)
{
	struct winsize w;
	for (unsigned i = 0; i < sizeof numbers / sizeof *numbers; i++)
		if (info ? !strcmp(name, numbers[i].info) : !strncmp(name, numbers[i].cap, 2)) {
			if (i < 2 && !ioctl(1, TIOCGWINSZ, &w))
				return i ? w.ws_row : w.ws_col;
			return numbers[i].value;
		}
	return -1;
}

int tgetent(char *b, const char *name) { if (b) *b = 0; return 1; }
int tgetnum(const char *name) { return number(name, 0); }
int tgetflag(const char *name)
{
	for (int i = 0; *flags[i]; i++)
		if (!strncmp(name, flags[i], 2))
			return 1;
	return 0;
}
char *tgetstr(const char *name, char **area)
{
	const char *s = find(name, 0);
	char *p;
	if (!s)
		return 0;
	if (!area || !*area)
		return (char *)s;
	p = strcpy(*area, s);
	*area += strlen(s) + 1;
	return p;
}
/* Both ways of writing where the numbers go, as far as the table above uses them. */
static char *fill(const char *s, int a, int b)
{
	static char out[4][128];
	static int turn;
	char *start = out[turn = (turn + 1) % 4], *p = start;
	int v[2] = {a, b}, n = 0;
	for (; *s && p < start + 100; s++) {
		if (*s != '%')
			*p++ = *s;
		else if (*++s == 'i')
			v[0]++, v[1]++;
		else if (*s == 'p' && s[1])
			n = *++s - '1';
		else if (*s == 'd')
			p += sprintf(p, "%d", v[n++ & 1]);
		else
			*p++ = *s;
	}
	*p = 0;
	return start;
}
char *tgoto(const char *s, int column, int row) { return s ? fill(s, row, column) : 0; }
char *tparm(const char *s, ...)
{
	va_list ap;
	int a, b;
	va_start(ap, s);
	a = va_arg(ap, int), b = va_arg(ap, int);
	va_end(ap);
	return s ? fill(s, a, b) : 0;
}
int tputs(const char *s, int lines, int (*out)(int))
{
	if (!s)
		return -1;
	while ((*s >= '0' && *s <= '9') || *s == '.' || *s == '*')
		s++;
	for (; *s; s++) {
		if (s[0] == '$' && s[1] == '<' && strchr(s, '>')) {     /* a pause of terminfo */
			s = strchr(s, '>');
			continue;
		}
		host_call((void *)out, *s);
	}
	return 0;
}
int _putchar(int c) { return putchar(c); }
int putp(const char *s) { return tputs(s, 1, _putchar); }
int setupterm(const char *t, int fd, int *e) { if (e) *e = 1; return 0; }
char *tigetstr(const char *n) { return (char *)find(n, 1); }
int tigetnum(const char *n) { return number(n, 1); }
int tigetflag(const char *n) { return !strcmp(n, "am") || !strcmp(n, "msgr"); }
