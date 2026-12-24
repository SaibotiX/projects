/* The network, as far as a program asks for it: there is none, and each call says so. Without the
   headers, since each of these answers the same whatever it is given. */
#include <errno.h>
#include <stddef.h>
int h_errno;
#define NONE(name) int name() { errno = ENETDOWN; return -1; }
#define NOBODY(name) void *name() { h_errno = 1; return NULL; }
NONE(socket) NONE(socketpair) NONE(connect) NONE(bind) NONE(listen) NONE(accept) NONE(setsockopt)
NONE(getpeername) NONE(getsockname) NONE(sendto) NONE(recvfrom)
NOBODY(gethostbyname) NOBODY(gethostbyaddr) NOBODY(getservbyname) NOBODY(getprotobyname)
void herror(const char *s) {}
