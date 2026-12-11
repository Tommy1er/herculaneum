# Expected matrix (and what it proves)

Refs under test (pinned 2026-12-11):

- base: `ScrollPrize/villa:main` `2448d492f88da02415791a8c689cc06309d0550d`
- branch: `daskaersan/villa:mask-255` `e6fde23a61c42647f173fd896dc38d7236ddd3bc`
  (`618941de` vc_reader, `b7ce507e` spiral-fitting, `e6fde23a` dinovol)

Probe values 0 / 1 / 128 / 254 / 255, mask dtypes uint8 / uint16 / float32,
mask resolution 1x (same grid) and 2x (finer). Fixture: 6x6 grid, all Z > 0,
probe values on the diagonal, background 255.

## 1. Loader verdict (load_quad_from_tifxyz, reader actually used)

- **base**: vertex stays valid for 1 / 128 / 254 (the #2440 rule: drop only on an
  all-zero mask pixel); invalid only at 0.
- **mask-255**: vertex is valid ONLY at 255 (0 / 1 / 128 / 254 all invalidate),
  for the three dtypes. This is the behaviour daskaersan's commits pin.

## 2. QuadSurface::vertexMask() raw bytes

- **1x mask (same grid)**: raw bytes equal the probe value on BOTH trees
  (sx==1 && sy==1 early return; normalizeMaskChannel never thresholds).
  base == mask-255 here: the branch does NOT touch this path.
- **2x mask (finer)**: validityFromMask applies >=255 on BOTH trees:
  byte is 255 only for the 255 probe, 0 for 0 / 1 / 128 / 254.

## 3. The demonstrated hole (same-grid, 1x)

On mask-255, for every dtype, at probe values 1 / 128 / 254:

- the loader says the vertex is INVALID (vertex_valid: false),
- vertexMask() returns a NONZERO byte (1 / 128 / 254), so any caller doing
  truthiness on the mask (e.g. QuadSurface.cpp line ~699, "if (!mask(cell) ...)")
  treats the vertex as valid.

Loader and vertexMask() therefore DISAGREE on the same-grid path, while they
AGREE on the finer path. That inconsistency is the finding to hand back to
daskaersan (established by inspection: the QuadSurface.cpp blob is identical on
both refs; this test turns it into measured, reproducible evidence).

## 4. Scope note (data)

The P2 audit (84 real masks) found only 0/255 values on current real data, so
the hole does not trigger on today's cleaned surfaces; it is a latent contract
inconsistency between the two code paths, worth documenting or fixing in
vertexMask() (apply the >=255 rule on the same-grid early return too).
