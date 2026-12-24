#!/bin/sh
# Builds the engine for the page. Needs zig, so only whoever changes engine/neox.c runs this.
# Give ZIG_GLOBAL_CACHE_DIR and ZIG_LOCAL_CACHE_DIR a temporary folder first.
cd "$(dirname "$0")/.."
${ZIG:-../../.tools/zig/zig} cc -target wasm32-freestanding -O3 -ffast-math -fno-finite-math-only \
  -mbulk-memory -msimd128 -nostdlib -Wl,--no-entry -Wl,--export-memory -Wl,-z,stack-size=1048576 \
  -o web/neox.wasm engine/neox.c
