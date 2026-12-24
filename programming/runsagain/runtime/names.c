/* Variables of the old terminal library. Alone in this file, because many programs have their own. */
#include <sys/ioctl.h>
char PC, *UP = "\33[A", *BC = "\b";
short ospeed = 13;
struct sgttyb _tty = {13, 13, 127, 21, 0};
