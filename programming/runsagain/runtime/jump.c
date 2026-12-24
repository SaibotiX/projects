/* setjmp and longjmp for clang -mllvm -wasm-enable-sjlj: what the compiler calls. */
#include <stdint.h>
__asm__(".tagtype __c_longjmp i32\n.globl __c_longjmp\n__c_longjmp:\n");
struct state { void *id; uint32_t label; struct { void *env; int value; } arg; };
void __wasm_setjmp(void *env, uint32_t label, void *id) { struct state *s = env; s->id = id; s->label = label; }
uint32_t __wasm_setjmp_test(void *env, void *id) { struct state *s = env; return s->id == id ? s->label : 0; }
void __wasm_longjmp(void *env, int value)
{
	struct state *s = env;
	s->arg.env = env;
	s->arg.value = value ? value : 1;
	__builtin_wasm_throw(1, &s->arg);
}
