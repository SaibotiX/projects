#!/bin/sh
# Builds vendor/librandomx.so from RandomX v1.2.1, pinned by commit. Needs git, gcc and g++.
set -e
cd "$(dirname "$0")"
mkdir -p vendor/obj
[ -d vendor/randomx-src ] || git clone -q --depth 1 --branch v1.2.1 \
  https://github.com/tevador/RandomX vendor/randomx-src
test "$(git -C vendor/randomx-src rev-parse HEAD)" = 102f8acf90a7649ada410de5499a7ec62e49e1da
cd vendor/randomx-src/src
for f in aes_hash bytecode_machine cpu dataset soft_aes vm_interpreted allocator \
    assembly_generator_x86 instruction randomx superscalar vm_compiled vm_interpreted_light \
    blake2_generator instructions_portable virtual_machine vm_compiled_light jit_compiler_x86; do
  g++ -std=c++11 -O2 -fPIC -maes -c $f.cpp -o ../../obj/$f.o
done
for f in argon2_ref virtual_memory argon2_core reciprocal blake2/blake2b; do
  gcc -O2 -fPIC -maes -c $f.c -o ../../obj/$(basename $f).o
done
gcc -O2 -fPIC -mssse3 -c argon2_ssse3.c -o ../../obj/argon2_ssse3.o
gcc -O2 -fPIC -mavx2 -c argon2_avx2.c -o ../../obj/argon2_avx2.o
gcc -fPIC -c jit_compiler_x86_static.S -o ../../obj/jit_compiler_x86_static.o
g++ -shared -Wl,-z,noexecstack -o ../../librandomx.so ../../obj/*.o -lpthread
echo "built vendor/librandomx.so"
