// No C library is linked: a failed assumption stops the module, and JavaScript sees an exception.
#define assert(x) ((x) ? (void)0 : __builtin_trap())
