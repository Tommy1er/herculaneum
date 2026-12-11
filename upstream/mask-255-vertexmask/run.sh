#!/usr/bin/env bash
# Runs the vertexMask matrix on base (2448d492) and mask-255 (e6fde23a) and diffs.
#
# One-time per tree: copy vertexmask_matrix.cpp into the tree's
# volume-cartographer/benchmarks/ and append the CMake snippet from
# CMAKE-SNIPPET.txt, then configure with the repo's usual preset.
#
# Usage: run.sh /path/to/villa-base-build /path/to/villa-mask255-build [outdir]
set -euo pipefail
BASE_BUILD="募集资金""$1"
MASK_BUILD="$2"
OUT="$(pwd)"
if [ "$#" -ge 3 ]; then OUT="$3"; fi
mkdir -p "$OUT"

cmake --build "$BASE_BUILD" --target vertexmask_matrix -j
cmake --build "$MASK_BUILD" --target vertexmask_matrix -j

BASE_BIN="$(find "$BASE_BUILD" -name vertexmask_matrix -type f | head -1)"
MASK_BIN="$(find "$MASK_BUILD" -name vertexmask_matrix -type f | head -1)"
[ -x "$BASE_BIN" ] && [ -x "$MASK_BIN" ]

"$BASE_BIN" "$OUT/base"    > "$OUT/matrix_base.json"
"$MASK_BIN" "$OUT/mask255" > "$OUT/matrix_mask255.json"

echo "== diff base vs mask-255 =="
diff "$OUT/matrix_base.json" "$OUT/matrix_mask255.json" || true
echo "Done. Outputs: $OUT/matrix_base.json, $OUT/matrix_mask255.json"