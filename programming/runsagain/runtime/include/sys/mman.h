#ifndef _SYS_MMAN_H
#define _SYS_MMAN_H
#include <sys/types.h>
/* A file as memory: read whole when it is asked for. Changes do not go back to the file. */
#define PROT_NONE 0
#define PROT_READ 1
#define PROT_WRITE 2
#define PROT_EXEC 4
#define MAP_SHARED 1
#define MAP_PRIVATE 2
#define MAP_FIXED 16
#define MAP_ANON 32
#define MAP_ANONYMOUS 32
#define MAP_FILE 0
#define MAP_FAILED ((void *)-1)
#define MADV_NORMAL 0
#define MADV_SEQUENTIAL 2
#define MS_SYNC 4
void *mmap(void *, size_t, int, int, int, off_t);
int munmap(void *, size_t), msync(void *, size_t, int), madvise(void *, size_t, int), mprotect(void *, size_t, int);
#endif
