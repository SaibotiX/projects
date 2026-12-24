#!/bin/sh
# Builds vendor/silt, the evidence scanner, with RandomX v1.2.1 pinned by commit linked in.
# Needs git, gcc and g++.
set -e
cd "$(dirname "$0")"
mkdir -p vendor/obj
[ -d vendor/randomx-src ] || git clone -q --depth 1 --branch v1.2.1 \
  https://github.com/tevador/RandomX vendor/randomx-src
test "$(git -C vendor/randomx-src rev-parse HEAD)" = 102f8acf90a7649ada410de5499a7ec62e49e1da
SRC=vendor/randomx-src/src
OBJ=vendor/obj
if [ ! -f $OBJ/done ]; then
  for f in aes_hash bytecode_machine cpu dataset soft_aes vm_interpreted allocator \
      assembly_generator_x86 instruction randomx superscalar vm_compiled vm_interpreted_light \
      blake2_generator instructions_portable virtual_machine vm_compiled_light jit_compiler_x86; do
    g++ -std=c++11 -O2 -maes -c $SRC/$f.cpp -o $OBJ/$f.o
  done
  for f in argon2_ref virtual_memory argon2_core reciprocal blake2/blake2b; do
    gcc -O2 -maes -c $SRC/$f.c -o $OBJ/$(basename $f).o
  done
  gcc -O2 -mssse3 -c $SRC/argon2_ssse3.c -o $OBJ/argon2_ssse3.o
  gcc -O2 -mavx2 -c $SRC/argon2_avx2.c -o $OBJ/argon2_avx2.o
  gcc -c $SRC/jit_compiler_x86_static.S -o $OBJ/jit_compiler_x86_static.o
  touch $OBJ/done
fi
g++ -std=c++17 -O2 -Wall -Wextra -I$SRC -o vendor/silt native/silt.cpp $OBJ/*.o \
  -lpthread -Wl,-z,noexecstack
echo "built vendor/silt"
