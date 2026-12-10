# Projet de commentaire — villa #2482 : suivi audit des masques réels ATLAS-15k

**Statut : BROUILLON — NE PAS PUBLIER EN L'ÉTAT.**

Deux portes avant publication :

1. **Validation indépendante des chiffres** (ChatGPT) — [`verify_audit_numbers.py`](verify_audit_numbers.py) (cette branche) rejoue l'intégralité du contrôle : réagrégation des histogrammes depuis `audit.csv`, recollement `manifest.csv`/`audit.csv` par uuid, contrôle bout-en-bout d'une surface (SHA-256 → décodage → recomptage → `meta.json`). Run de référence du 10 déc. : aucun écart, exit 0.
2. **Accord du Directeur**.

Canal de publication : le plugin GitHub n'a pas accès à `ScrollPrize/villa` (vérifié le 10 déc.) → publier sous le compte **Tommy1er**, ou ajouter le dépôt au périmètre de l'App GitHub (Settings → Applications → GitHub App → Repository access) pour un accès direct futur.

Cible : commentaire de suivi sur [#2482](https://github.com/ScrollPrize/villa/issues/2482), en réponse à nos commentaires des 8 et 10 déc. Le lien de reproductibilité pointe vers la branche `glm/p1p2-real-data-audit` tant que la PR de consolidation n'est pas fusionnée ; le remplacer par le lien `main` après fusion.

---

## Texte à publier (anglais)

> **Follow-up: audit of the real `mask.tif` files shipped with `ATLAS-15k_surfaces_cleaned` — no intermediate mask value observed**
>
> Hi all — following up on our previous comments (Dec 8–10). We audited the real mask files served at `dl.ash2txt.org/datasets/surfaces/ATLAS-15k_surfaces_cleaned/`:
>
> - deterministic sample: per papyrus, first acquisition + first 3 (sorted) surfaces → **84 masks across 28 papyri**, **3,922,496 pixels**;
> - every mask is **strictly binary**: 317,344 pixels at 0 (8.09%) and 3,605,152 at 255 (91.91%) — **zero pixel in 1..254**;
> - masks are uint8, single-page, LZW-compressed TIFFs; grid sizes 40,000–65,536 px.
>
> Method (no `vc_reader`, no GPU): per-surface `meta.json` + `mask.tif` fetched from the server, SHA-256 verified against our manifest, decoded with `tifffile` + `imagecodecs`; histograms re-aggregated by an independent script (`verify_audit_numbers.py`); one surface cross-checked end-to-end (hash → decode → recount → `meta.json`). All published figures reproduce with no deviation.
>
> One semantics caveat we had to pin down for the *cleaned* variant: in `meta.json`, `valid_nodes` equals the **full grid size** (`valid_fraction: 1.0`), while the count of 255s in `mask.tif` matches `fixed.valid_nodes`, i.e. the **pre-cleaning** valid-node count. The served masks therefore do not encode post-cleaning validity, and a strictly binary mask may reflect the cleaning pipeline as much as the original writer. (The dataset's `fix_results.csv` documents a −7.81% valid-node reduction during cleaning.)
>
> Consequence for #2482: on this published (cleaned) data we still have **no evidence that the reader-vs-reader divergence (mask values 1..254) affects real data today** — consistent with the scope note in our previous comment. The question stays open for any writer that emits intermediate values; auditing the raw HuggingFace original (`Qualzz20/ATLAS-15k`) is the natural next step we are considering.
>
> Reproducibility (tables + scripts, no raw data redistribution): [Tommy1er/herculaneum · `upstream/2482/real-data`](https://github.com/Tommy1er/herculaneum/tree/glm/p1p2-real-data-audit/upstream/2482/real-data) — will point to `main` once our consolidation PR is merged.
>
> Happy to run any additional check the maintainers would find useful.
