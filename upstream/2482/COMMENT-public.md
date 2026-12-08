# Commentaire publié sur villa #2482 (traceabilité)

- **Auteur :** Abdoulaye Dolo (`Tommy1er`) — conformément à AGENTS.md, c'est le directeur qui soumet.
- **Date de publication :** 8 décembre 2026.
- **Lien exact :** https://github.com/ScrollPrize/villa/issues/2482#issuecomment-7521872618
- **Vérification indépendante :** chaque affirmation du texte ci-dessous a été revérifiée dans les sources officielles au commit `5ed39b4be7801ebc86018d2f6d72da58d1a8062c` — voir `docs/verification/2026-12-08-claude-2482-relecture.md`.

---

## Texte publié (copie intégrale)

> Follow-up with a second implementation in view. We built `vc_reader` and the object-store ingestion from source at `659e2fa` and fed both the same synthetic 12×12 tifxyz, one probe vertex per mask value:
>
> | mask value | `vc_reader` (`tifxyz::Reader`) | `vc_object_ingest` |
> |---|---|---|
> | 0 | invalid | invalid |
> | 1 / 128 / 254 | **valid** | invalid |
> | 255 | valid | valid |
>
> All other vertices agree. A static read of `main` at `5ed39b4` (8 Dec) shows both rules still in place, each pinned by a test: `vc_reader/tests/test_tifxyz.py` keeps a vertex whose mask value is 1, while `vc_object_store/tests/cpp/test_object_store_surface_tifxyz.cpp` ([L72](https://github.com/ScrollPrize/villa/blob/5ed39b4be7801ebc86018d2f6d72da58d1a8062c/vc_object_store/tests/cpp/test_object_store_surface_tifxyz.cpp#L72)) expects 128 to invalidate.
>
> So #2703 can align `tifxyz_format.md` §4.3 with `vc_reader`, but the "< 255" rule stays in `validityFromMask` ([TypedGeometry.cpp#L55](https://github.com/ScrollPrize/villa/blob/5ed39b4be7801ebc86018d2f6d72da58d1a8062c/vc_object_store/src/geometry/TypedGeometry.cpp#L55)), in `vc_object_store/docs/ingestion.md` ([L75-L77](https://github.com/ScrollPrize/villa/blob/5ed39b4be7801ebc86018d2f6d72da58d1a8062c/vc_object_store/docs/ingestion.md#L75-L77)) and in `tifxyz_format.md` [L143](https://github.com/ScrollPrize/villa/blob/5ed39b4be7801ebc86018d2f6d72da58d1a8062c/lasagna/tifxyz_format.md#L143), which #2703 leaves unchanged.
>
> The two rules also meet inside VC3D. `load_quad_from_tifxyz` reads through `vc_reader` (only 0 invalidates), but `QuadSurface::vertexMask()` switches to `validityFromMask` when the mask is finer than the grid ([QuadSurface.cpp#L664-L668](https://github.com/ScrollPrize/villa/blob/5ed39b4be7801ebc86018d2f6d72da58d1a8062c/volume-cartographer/core/src/QuadSurface.cpp#L664-L668)), and `QuadSurfaceStore` applies `validityFromMask` when a surface's `mask` channel is written to the object store ([L65-L72](https://github.com/ScrollPrize/villa/blob/5ed39b4be7801ebc86018d2f6d72da58d1a8062c/volume-cartographer/core/src/QuadSurfaceStore.cpp#L65-L72), [L173](https://github.com/ScrollPrize/villa/blob/5ed39b4be7801ebc86018d2f6d72da58d1a8062c/volume-cartographer/core/src/QuadSurfaceStore.cpp#L173), [L232](https://github.com/ScrollPrize/villa/blob/5ed39b4be7801ebc86018d2f6d72da58d1a8062c/volume-cartographer/core/src/QuadSurfaceStore.cpp#L232)). For a mask with values 1..254, a vertex VC3D shows as valid would then be stored as invalid. This part comes from reading the code; we have not run VC3D on it.
>
> Scope: masks written by VC3D are 0/255 (`QuadSurface::validMask`), and as the issue notes, no published tifxyz carries a `mask.tif`, so we know of no affected real data. This is an interoperability question, not a data finding.
>
> Which rule is intended across the repo: "0 invalidates" or "< 255 invalidates"? Once that is settled, we would be glad to propose a small change that puts `vc_reader`, `validityFromMask`, their tests and the docs on one rule, and to check it on a real segment.
>
> Reproduction script, CI run and JSON: https://github.com/Tommy1er/herculaneum/tree/main/upstream/2482
> AI assistance (Claude, ChatGPT) was used for the reproduction and the code reading.
