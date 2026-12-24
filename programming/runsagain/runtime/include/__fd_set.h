#ifndef OLD_FD_H
#define OLD_FD_H
#include <__typedef_fd_set.h>
#undef FD_SETSIZE
#define FD_SETSIZE 256
#define FD_SET(d, s) ((void)((s)->fds_bits[(d) / 32] |= 1U << (d) % 32))
#define FD_CLR(d, s) ((void)((s)->fds_bits[(d) / 32] &= ~(1U << (d) % 32)))
#define FD_ISSET(d, s) (((s)->fds_bits[(d) / 32] >> (d) % 32 & 1) != 0)
#define FD_ZERO(s) do { for (int i_ = 0; i_ < 8; i_++) (s)->fds_bits[i_] = 0; } while (0)
typedef unsigned int fd_mask;
#define NFDBITS 32
#endif
