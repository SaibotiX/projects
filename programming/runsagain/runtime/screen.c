/* The part of PDCurses that differs from machine to machine: it writes for web/terminal.js. */

#include "pdcurses/curspriv.h"
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <termios.h>
#include <unistd.h>

__attribute__((import_module("old"), import_name("key"))) extern int host_key(int ms);
__attribute__((import_module("old"), import_name("sleep"))) extern int host_sleep(int ms);

static struct termios shell_mode, prog_mode;
static struct { short f, b; } pairs[PDC_COLOR_PAIRS];
static char out[16384];
static int fill;

static void flush(void)
{
	if (fill)
		write(1, out, fill);
	fill = 0;
}
static void put(const char *s)
{
	int n = strlen(s);
	if (fill + n > (int)sizeof out)
		flush();
	memcpy(out + fill, s, n);
	fill += n;
}

static void size(int *rows, int *cols)
{
	struct winsize w;
	*rows = 24, *cols = 80;
	if (!ioctl(1, TIOCGWINSZ, &w) && w.ws_row)
		*rows = w.ws_row, *cols = w.ws_col;
}
int PDC_get_rows(void) { int r, c; size(&r, &c); return r; }
int PDC_get_columns(void) { int r, c; size(&r, &c); return c; }

/* cbreak() and raw() only set a mark in PDCurses; the terminal follows it before each wait. */
static void set_mode(void)
{
	struct termios t = shell_mode;
	t.c_lflag &= ~(ICANON | ECHO | ISIG);
	if (!SP->raw_inp)
		t.c_lflag |= ISIG;
	t.c_iflag = 0;                  /* Enter is 13 for a program that reads past curses, as it was */
	t.c_cc[VMIN] = 1;
	t.c_cc[VTIME] = 0;
	if (memcmp(&t, &prog_mode, sizeof t))
		tcsetattr(0, TCSANOW, &t);
	prog_mode = t;
}

int PDC_scr_open(int argc, char **argv)
{
	SP = calloc(1, sizeof(SCREEN));
	if (!SP)
		return ERR;
	fflush(stdout);
	tcgetattr(0, &shell_mode);
	SP->orig_attr = FALSE;
	SP->autocr = TRUE;
	SP->visibility = 1;
	SP->lines = PDC_get_rows();
	SP->cols = PDC_get_columns();
	SP->mono = FALSE;
	SP->_restore = 0;
	SP->termattrs = A_COLOR | A_REVERSE | A_BOLD | A_UNDERLINE | A_BLINK | A_ITALIC;
	COLORS = 16;
	for (int i = 0; i < PDC_COLOR_PAIRS; i++)
		pairs[i].f = 7, pairs[i].b = 0;
	set_mode();
	put("\33[?1049h\33[m\33[H\33[2J");
	flush();
	return OK;
}
void PDC_reset_shell_mode(void)
{
	tcsetattr(0, TCSANOW, &shell_mode);
	memset(&prog_mode, 0, sizeof prog_mode);
}
void PDC_scr_close(void)
{
	char s[48];
	sprintf(s, "\33[m\33[%d;1H\33[?25h\33[?1049l", LINES);
	put(s);
	flush();
	PDC_reset_shell_mode();
}
void PDC_scr_free(void) { free(SP); SP = NULL; }
void PDC_reset_prog_mode(void)
{
	memset(&prog_mode, 0, sizeof prog_mode);
	put("\33[?1049h");
	flush();
	set_mode();
}
int PDC_resize_screen(int r, int c) { return OK; }
void PDC_restore_screen_mode(int i) {}
void PDC_save_screen_mode(int i) {}
const char *PDC_sysname(void) { return "the browser"; }
void PDC_set_keyboard_binary(bool on) {}

void PDC_gotoyx(int y, int x)
{
	char s[32];
	sprintf(s, "\33[%d;%dH", y + 1, x + 1);
	put(s);
	flush();
}

static void attributes(chtype a)
{
	char s[48];
	int p = PAIR_NUMBER(a);
	put("\33[m");
	if (a & A_BOLD)
		put("\33[1m");
	if (a & A_UNDERLINE)
		put("\33[4m");
	if (a & A_BLINK)
		put("\33[5m");
	if (a & A_REVERSE)
		put("\33[7m");
	if (SP->color_started && (pairs[p].f != 7 || pairs[p].b != 0)) {
		int f = pairs[p].f, b = pairs[p].b;
		if (f >= 0) {
			sprintf(s, "\33[%dm", f < 8 ? 30 + f : 82 + f);
			put(s);
		}
		if (b >= 0) {
			sprintf(s, "\33[%dm", b < 8 ? 40 + b : 92 + b);
			put(s);
		}
	}
}

/* Line drawing, as UTF-8. */
static const char *const drawn[128] = {
	['j'] = "┘", ['k'] = "┐", ['l'] = "┌", ['m'] = "└", ['n'] = "┼", ['q'] = "─",
	['t'] = "├", ['u'] = "┤", ['v'] = "┴", ['w'] = "┬", ['x'] = "│", ['o'] = "⎺",
	['s'] = "⎽", ['`'] = "◆", ['a'] = "▒", ['f'] = "°", ['g'] = "±", ['~'] = "·",
	['h'] = "▒", ['0'] = "█", ['+'] = "→", [','] = "←", ['-'] = "↑", ['.'] = "↓",
	['y'] = "≤", ['z'] = "≥", ['{'] = "π", ['|'] = "≠", ['}'] = "£",
};

void PDC_transform_line(int y, int x, int n, const chtype *s)
{
	chtype last = 0;
	char one[32];
	sprintf(one, "\33[%d;%dH", y + 1, x + 1);
	put(one);
	for (int i = 0; i < n; i++) {
		chtype a = s[i] & (A_ATTRIBUTES ^ A_ALTCHARSET);
		int c = s[i] & 0xff;
		if (!i || a != last)
			attributes(last = a);
		if ((s[i] & A_ALTCHARSET) && c < 128 && drawn[c])
			put(drawn[c]);
		else if (c < 128) {
			one[0] = c < 32 || c == 127 ? ' ' : c;
			one[1] = 0;
			put(one);
		} else {
			one[0] = 0xc0 | c >> 6;
			one[1] = 0x80 | (c & 0x3f);
			one[2] = 0;
			put(one);
		}
	}
	put("\33[m");
	flush();
}

void PDC_beep(void) { put("\a"); flush(); }
void PDC_napms(int ms) { set_mode(); host_sleep(ms); }
int PDC_curs_set(int v)
{
	int old = SP->visibility;
	SP->visibility = v;
	put(v ? "\33[?25h" : "\33[?25l");
	flush();
	return old;
}
int PDC_get_cursor_mode(void) { return 1; }
bool PDC_can_change_color(void) { return FALSE; }
int PDC_color_content(short c, short *r, short *g, short *b)
{
	*r = c & 1 ? 1000 : 0, *g = c & 2 ? 1000 : 0, *b = c & 4 ? 1000 : 0;
	return OK;
}
int PDC_init_color(short c, short r, short g, short b) { return ERR; }
void PDC_init_pair(short p, short f, short b) { pairs[p].f = f; pairs[p].b = b; }
int PDC_pair_content(short p, short *f, short *b) { *f = pairs[p].f; *b = pairs[p].b; return OK; }
int PDC_set_blink(bool on) { return OK; }
int PDC_set_bold(bool on) { return OK; }
void PDC_set_title(const char *t) {}
bool PDC_has_mouse(void) { return FALSE; }
int PDC_mouse_set(void) { return ERR; }
int PDC_modifiers_set(void) { return OK; }
unsigned long PDC_get_key_modifiers(void) { return 0; }

/* ---- keys. PDCurses looks twenty times a second; here the program sleeps until a key comes. */

static int pushed[256], count;

static int next_byte(int ms)
{
	unsigned char c;
	int k;
	do
		k = host_key(ms);
	while (k < 0);
	return k > 0 && read(0, &c, 1) == 1 ? c : -1;
}
static int read_key(int ms, bool keypad)
{
	static const char final[] = "ABCDHFZ";
	static const int code[] = {KEY_UP, KEY_DOWN, KEY_RIGHT, KEY_LEFT, KEY_HOME, KEY_END, KEY_BTAB};
	int c = next_byte(ms), n = 0;
	if (c == 127 && keypad)
		return KEY_BACKSPACE;
	if (c != 27 || !keypad || host_key(0) < 1)
		return c;
	c = next_byte(0);
	if (c != '[' && c != 'O') {
		PDC_ungetch(c);
		return 27;
	}
	while ((c = next_byte(0)) >= '0' && c <= '9')
		n = n * 10 + c - '0';
	if (c == '~')
		return n == 2 ? KEY_IC : n == 3 ? KEY_DC : n == 5 ? KEY_PPAGE : n == 6 ? KEY_NPAGE :
			n == 1 ? KEY_HOME : n == 4 ? KEY_END : n >= 11 && n <= 15 ? KEY_F(n - 10) :
			n >= 17 && n <= 21 ? KEY_F(n - 11) : n == 23 || n == 24 ? KEY_F(n - 12) : 27;
	if (c >= 'P' && c <= 'S')
		return KEY_F(c - 'P' + 1);
	for (int i = 0; final[i]; i++)
		if (c == final[i])
			return code[i];
	return 27;
}

int wgetch(WINDOW *win)
{
	static char line[512];
	static int have, given;
	int key, ms;
	if (!win || !SP)
		return ERR;
	if (!(win->_flags & _PAD) && ((!win->_leaveit && (win->_begx + win->_curx != SP->curscol ||
	    win->_begy + win->_cury != SP->cursrow)) || is_wintouched(win)))
		wrefresh(win);
	if (count)
		return pushed[--count];
	if (given < have)
		return line[given++];
	have = given = 0;
	set_mode();
	ms = SP->delaytenths ? SP->delaytenths * 100 : win->_delayms ? win->_delayms : win->_nodelay ? 0 : -1;
	for (;;) {
		key = read_key(ms, win->_use_keypad);
		if (key < 0)
			return ERR;
		if (key == '\r' && SP->autocr)
			key = '\n';
		if (SP->raw_inp || SP->cbreak || key > 255 || win->_nodelay) {
			if (SP->echo && key < 256) {
				waddch(win, key);
				wrefresh(win);
			}
			return key;
		}
		/* neither cbreak() nor raw(): the program gets whole lines */
		if (key == '\b' || key == 127) {
			if (have) {
				have--;
				if (SP->echo)
					waddstr(win, "\b \b");
			}
		} else if (have < (int)sizeof line - 1) {
			line[have++] = key;
			if (SP->echo)
				waddch(win, key);
		}
		if (SP->echo)
			wrefresh(win);
		if (key == '\n')
			return line[given++];
	}
}
int mvgetch(int y, int x) { return move(y, x) == ERR ? ERR : wgetch(stdscr); }
int mvwgetch(WINDOW *w, int y, int x) { return wmove(w, y, x) == ERR ? ERR : wgetch(w); }
int PDC_ungetch(int c) { if (count == 256) return ERR; pushed[count++] = c; return OK; }
int flushinp(void) { count = 0; tcflush(0, TCIFLUSH); return OK; }
void PDC_flushinp(void) { tcflush(0, TCIFLUSH); }
bool PDC_check_key(void) { return host_key(0) > 0; }
int PDC_get_key(void) { return read_key(-1, TRUE); }
int PDC_getclipboard(char **t, long *n) { return PDC_CLIP_EMPTY; }
int PDC_setclipboard(const char *t, long n) { return PDC_CLIP_ACCESS_ERROR; }
int PDC_freeclipboard(char *t) { return OK; }
int PDC_clearclipboard(void) { return OK; }
