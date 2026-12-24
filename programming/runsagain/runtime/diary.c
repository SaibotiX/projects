/* The diary of the system: nobody reads it here. */
#include <stdarg.h>
void openlog(const char *a, int b, int c) {}
void closelog(void) {}
int setlogmask(int m) { return m; }
void syslog(int p, const char *f, ...) {}
void vsyslog(int p, const char *f, va_list ap) {}
