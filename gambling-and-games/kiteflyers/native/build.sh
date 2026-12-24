#!/bin/bash
# Builds web/lib/curve-code.js, which is committed; needed again only when a file in this folder changes.
set -e
cd "$(dirname "$0")"
OUT=$(mktemp -d)
export ZIG_LOCAL_CACHE_DIR=$OUT ZIG_GLOBAL_CACHE_DIR=$OUT
EXPORTS=""
for f in points_at scalars_at result_at bytes_at decode encode add_two eight_times times_base times onto_curve sum_of; do
  EXPORTS="$EXPORTS -Wl,--export=$f"
done
../../../.tools/zig/zig cc -target wasm32-freestanding -nostdlib -O2 -fno-sanitize=undefined -I. \
  -Wl,--no-entry -Wl,--strip-all $EXPORTS -o "$OUT/curve.wasm" curve.c crypto-ops.c crypto-ops-data.c
{ echo "// Made by native/build.sh from native/curve.c and Monero's crypto-ops.c. Do not edit."
  echo "export default '$(base64 -w0 "$OUT/curve.wasm")';"; } > ../web/lib/curve-code.js
ls -l ../web/lib/curve-code.js
rm -rf "$OUT"
