#ifndef _SYS_IOCTL_H
#define _SYS_IOCTL_H
#define __NEED_struct_winsize
#include <bits/alltypes.h>
struct ttysize { unsigned short ts_lines, ts_cols, ts_xxx, ts_yyy; };
struct termio { unsigned short c_iflag, c_oflag, c_cflag, c_lflag; char c_line; unsigned char c_cc[8]; };
struct sgttyb { char sg_ispeed, sg_ospeed, sg_erase, sg_kill; short sg_flags; };
struct tchars { char t_intrc, t_quitc, t_startc, t_stopc, t_eofc, t_brkc; };
struct ltchars { char t_suspc, t_dsuspc, t_rprntc, t_flushc, t_werasc, t_lnextc; };
int ioctl(int, int, ...);
int gtty(int, struct sgttyb *), stty(int, const struct sgttyb *);
#define TCGETS 0x5401
#define TCSETS 0x5402
#define TCSETSW 0x5403
#define TCSETSF 0x5404
#define TCGETA 0x5405
#define TCSETA 0x5406
#define TCSETAW 0x5407
#define TCSETAF 0x5408
#define TCSBRK 0x5409
#define TCXONC 0x540a
#define TCFLSH 0x540b
#define TIOCEXCL 0x540c
#define TIOCNXCL 0x540d
#define TIOCGPGRP 0x540f
#define TIOCSPGRP 0x5410
#define TIOCOUTQ 0x5411
#define TIOCSTI 0x5412
#define TIOCGWINSZ 0x5413
#define TIOCSWINSZ 0x5414
#define TIOCGSIZE 0x5413
#define FIONREAD 0x541b
#define TIOCINQ 0x541b
#define FIONBIO 0x5421
#define TIOCNOTTY 0x5422
#define TIOCSETD 0x5423
#define TIOCGETD 0x5424
#define FIONCLEX 0x5450
#define FIOCLEX 0x5451
#define TIOCGETP 0x7408
#define TIOCSETP 0x7409
#define TIOCSETN 0x740a
#define TIOCFLUSH 0x7410
#define TIOCSETC 0x7411
#define TIOCGETC 0x7412
#define TIOCGLTC 0x7474
#define TIOCSLTC 0x7475
#define TIOCLGET 0x747c
#define TIOCLSET 0x747d
#define TIOCLBIC 0x747e
#define TIOCLBIS 0x747f
#define TANDEM 01
#define CBREAK 02
#define LCASE 04
#define CRMOD 020
#define RAW 040
#define ODDP 0100
#define EVENP 0200
#define ANYP 0300
#ifndef XTABS
#define XTABS 06000
#endif
#ifndef ECHO
#define ECHO 010
#endif
#define TBDELAY 06000
#define NLDELAY 001400
#define CRDELAY 030000
#define VTDELAY 040000
#define BSDELAY 0100000
#define ALLDELAY 0177400
#ifndef B9600
#define B0 0
#define B50 1
#define B75 2
#define B110 3
#define B134 4
#define B150 5
#define B200 6
#define B300 7
#define B600 8
#define B1200 9
#define B1800 10
#define B2400 11
#define B4800 12
#define B9600 13
#define B19200 14
#define B38400 15
#endif
#ifndef CTRL
#define CTRL(c) ((c) & 037)
#endif
#define LCRTBS 01
#define LCRTERA 02
#define LCRTKIL 04
#define LCTLECH 0100
#define LLITOUT 040
#define NTTYDISC 2
#define OTTYDISC 0
#endif
