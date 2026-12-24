#ifndef OLD_TERM_H
#define OLD_TERM_H
#include <termcap.h>
int setupterm(const char *, int, int *);
char *tigetstr(const char *);
int tigetnum(const char *);
int tigetflag(const char *);
char *tparm(const char *, ...);
int putp(const char *);
#define clear_screen tigetstr("clear")
#define cursor_address tigetstr("cup")
#define cursor_home tigetstr("home")
#define cursor_up tigetstr("cuu1")
#define cursor_down tigetstr("cud1")
#define cursor_left tigetstr("cub1")
#define cursor_right tigetstr("cuf1")
#define clr_eol tigetstr("el")
#define clr_eos tigetstr("ed")
#define enter_standout_mode tigetstr("smso")
#define exit_standout_mode tigetstr("rmso")
#define enter_reverse_mode tigetstr("rev")
#define enter_bold_mode tigetstr("bold")
#define enter_dim_mode tigetstr("dim")
#define enter_blink_mode tigetstr("blink")
#define enter_underline_mode tigetstr("smul")
#define exit_underline_mode tigetstr("rmul")
#define exit_attribute_mode tigetstr("sgr0")
#define cursor_invisible tigetstr("civis")
#define cursor_normal tigetstr("cnorm")
#define enter_ca_mode tigetstr("smcup")
#define exit_ca_mode tigetstr("rmcup")
#define insert_line tigetstr("il1")
#define delete_line tigetstr("dl1")
#define bell tigetstr("bel")
#define keypad_xmit tigetstr("smkx")
#define keypad_local tigetstr("rmkx")
#define columns tigetnum("cols")
#define lines tigetnum("lines")
#endif
