#ifndef OLD_FD_SET_H
#define OLD_FD_SET_H
/* One bit for each file, as programs know that lay an int over it. */
typedef struct { unsigned int fds_bits[8]; } fd_set;
#endif
