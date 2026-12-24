#include <sys/ioctl.h>
#include <termios.h>
#ifndef VSWTCH
#define VSWTCH VSWTC
#define CNSWTCH 0
#endif
