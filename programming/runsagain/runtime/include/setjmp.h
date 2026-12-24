#ifndef OLD_SETJMP_H
#define OLD_SETJMP_H
#include_next <setjmp.h>
#undef _setjmp
#undef _longjmp
#undef sigsetjmp
#undef siglongjmp
#define _setjmp(b) setjmp(b)
#define _longjmp(b, v) longjmp(b, v)
#define sigsetjmp(b, m) setjmp(b)
#define siglongjmp(b, v) longjmp(b, v)
#define sigjmp_buf jmp_buf
#endif
