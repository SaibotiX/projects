/* The texts of all errors as a table. */
#include <string.h>
int sys_nerr = 80;
char *sys_errlist[80];
__attribute__((constructor)) static void fill(void)
{
	for (int i = 0; i < sys_nerr; i++)
		sys_errlist[i] = strerror(i);
}
