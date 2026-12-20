# Résultats H003 Cycle 1 (T30) — Évaluation unique multi-papyri, incertitude préinscrite et certificat T34

## Verdict synthétique

Sur **2 papyri physiques distincts** (`PHerc. Paris 4` et `PHerc. 1667`, **6 régions disjointes**, **`5 555 270` pixels de test supervisés**, `1 469 632` pixels d'encre, prévalence globale **`26,45 %`**, `364` blocs de `128 px` et `92` blocs de `256 px`) :

1. **Hypothèse principale (`glm_norm_contrast (G1) − B1`, pondération `papyrus`) — FALSIFIÉE** :
   - **Blocs `128 px` (`k = 1`, 364 blocs)** : `ΔF0.5 = −0,0615`, IC 95 % **`[−0,0825 ; −0,0403]`** (strictement **en dessous de zéro**).
   - **Blocs `256 px` (`k = 2`, 92 blocs)** : `ΔF0.5 = −0,0615`, IC 95 % **`[−0,0930 ; −0,0297]`** (strictement **en dessous de zéro**).
   - **G1 fait significativement moins bien que `B1`** (et moins bien que la référence naïve `all_ink` : `−0,0190`, IC 95 % `[−0,0249 ; −0,0136]` / `[−0,0292 ; −0,0103]`).
2. **Contraste secondaire préinscrit (`B1 − all_ink`, pondération `papyrus`) — POSITIF AUX DEUX ÉCHELLES** :
   - **Blocs `128 px` (`k = 1`, 364 blocs)** : `ΔF0.5 = +0,0426`, IC 95 % **`[+0,0236 ; +0,0614]`** (strictement **au-dessus de zéro**).
   - **Blocs `256 px` (`k = 2`, 92 blocs)** : `ΔF0.5 = +0,0426`, IC 95 % **`[+0,0142 ; +0,0697]`** (strictement **au-dessus de zéro**).
   - `B1` (`F0.5` agrégé = `0,3574`, pooled = `0,3605`) bat `all_ink` (`0,3149` / `0,3102`) sur **chacun des deux papyri pris séparément** (`PHercParis4` : `0,3165` vs `0,2543` ; `PHerc1667` : `0,3984` vs `0,3754`).
3. **Certificat indépendant T34 (`scripts/audit_multiregion.py`)** : **`207/207 checks passed — AUDIT OK`** (`audit-t34-report.json`), recalcul complet sans importer `herculaneum`.

---

## Traçabilité et commandes exactes

- **Commit Git d'évaluation** : `529a6ea47a7f258f2824965e1886197dc4484067` (`Merge PR #76`, `code_dirty_at_evaluation: false`, `code_dirty_at_uncertainty: false`).
- **Commit Git du gel (`frozen.json`)** : `8633ae0daecf27eb8ceba98db62dda4a695b7696` (`code_dirty_at_freeze: false`, PR #76 fusionnée dans `main`).
- **Empreintes du gel (`experiments/H003-cycle1/results/frozen.json`, intact)** :
  - SHA-256 brut : `e6f32ddd7915ad9b2b25dd8a657e8f5eda6f9b06b9cf2be3f9fca8e4f643bb73`
  - `frozen_digest` (vérifié par T34) : `e102bb3ff20a8238c247a5096420f652e6f3192a5ff370634deb272008dca22c`
- **Environnement Python** : `Python 3.12.16`, `numpy 2.5.5`, `scipy 1.18.1` (Linux x86_64).

```bash
# 1. Évaluation unique sur les 6 archives complètes (data/h003/*.npz)
.venv/bin/python scripts/run_multiregion.py evaluate \
  --frozen experiments/H003-cycle1/results/frozen.json \
  --data-dir data \
  --out experiments/H003-cycle1/results/scores.json

# 2. Bootstrap stratifié apparié préinscrit (seed 20261215, 10 000 tirages, blocs 128 et 256 px)
.venv/bin/python scripts/run_multiregion.py uncertainty \
  --frozen experiments/H003-cycle1/results/frozen.json \
  --scores experiments/H003-cycle1/results/scores.json \
  --out experiments/H003-cycle1/results/uncertainty.json

# 3. Audit indépendant T34 (sans import herculaneum)
.venv/bin/python scripts/audit_multiregion.py \
  --frozen experiments/H003-cycle1/results/frozen.json \
  --scores experiments/H003-cycle1/results/scores.json \
  --uncertainty experiments/H003-cycle1/results/uncertainty.json \
  --data-dir data \
  --report experiments/H003-cycle1/results/audit-t34-report.json
```

---

## Scores agrégés et par papyrus (`scores.json`)

| Méthode | **F0.5 agrégé (`papyrus`)** | F0.5 pooled | `PHercParis4` (P / R / F1 / **F0.5**) | `PHerc1667` (P / R / F1 / **F0.5**) |
|---|---:|---:|---|---|
| `all_no_ink` | **0,0000** | 0,0000 | `0,000 / 0,000 / 0,000 / 0,0000` | `0,000 / 0,000 / 0,000 / 0,0000` |
| `all_ink` | **0,3149** | 0,3102 | `0,214 / 1,000 / 0,353 / 0,2543` | `0,325 / 1,000 / 0,490 / 0,3754` |
| **`B1`** (`[24,41)`, pol `+1`, seuil `0,2371`) | **0,3574** | 0,3605 | `0,277 / 0,728 / 0,402 / 0,3165` | `0,352 / 0,843 / 0,497 / 0,3984` |
| **`glm_norm_contrast` (G1)** (`[30,35)`, pol `−1`, seuil `0,0`) | **0,2959** | 0,2925 | `0,215 / 0,529 / 0,305 / 0,2435` | `0,321 / 0,525 / 0,399 / 0,3483` |

### Détail par région (`by_region`)

| Région | Papyrus | Prévalence test | `all_ink` F0.5 | **`B1` F0.5** (AP) | **`G1` F0.5** (AP) |
|---|---|---:|---:|---|---|
| `P4-R1` | `PHercParis4` | `32,87 %` | `0,3797` | **`0,4265`** (`0,4109`) | `0,3574` (`0,3478`) |
| `P4-R2` | `PHercParis4` | `10,43 %` | `0,1271` | **`0,1913`** (`0,1993`) | `0,1187` (`0,1031`) |
| `P4-R3` | `PHercParis4` | `21,69 %` | `0,2571` | **`0,3154`** (`0,2786`) | `0,2492` (`0,2278`) |
| `P1667-R1` | `PHerc1667` | `39,56 %` | `0,4499` | **`0,4643`** (`0,4185`) | `0,4124` (`0,3900`) |
| `P1667-R2` | `PHerc1667` | `40,43 %` | `0,4589` | `0,4092` (`0,3682`) | `0,4255` (`0,3982`) |
| `P1667-R3` | `PHerc1667` | `16,62 %` | `0,1995` | **`0,2682`** (`0,2653`) | `0,1879` (`0,1607`) |

---

## Incertitude préinscrite (`uncertainty.json`, graine `20261215`, `10 000` tirages)

| Rôle | Comparaison (`A − B`) | `ΔF0.5` (`papyrus`) | IC 95 % — `128 px` (`k = 1`, 364 blocs) | IC 95 % — `256 px` (`k = 2`, 92 blocs) | Lecture |
|---|---|---:|---|---|---|
| **Principale** | `glm_norm_contrast − B1` | **`−0,0615`** | **`[−0,0825 ; −0,0403]`** | **`[−0,0930 ; −0,0297]`** | **Strictement < 0 (G1 falsifié)** |
| Secondaire | `glm_norm_contrast − all_ink` | `−0,0190` | `[−0,0249 ; −0,0136]` | `[−0,0292 ; −0,0103]` | Strictement < 0 |
| Secondaire | `B1 − all_ink` | **`+0,0426`** | **`[+0,0236 ; +0,0614]`** | **`[+0,0142 ; +0,0697]`** | **Strictement > 0 (gain B1)** |

---

## Limites et enseignements scientifiques

1. **Clôture propre de la piste G1 (et des heuristiques de contraste local)** : sur 6 régions / 2 papyri sans décalage de prévalence global (`26,0 %` réglage → `26,45 %` test), `glm_norm_contrast` échoue nettement face à `B1` (`−6,15` pts de F0.5) et même face à `all_ink`. Le fait que son seuil gelé tombe à `0,0` (écrêtage des valeurs négatives à `0`) illustre la fragilité de cette famille.
2. **Inférence conditionnelle aux 2 papyri observés** : avec seulement 2 papyri (`PHerc. Paris 4` à `7,91 µm` et `PHerc. 1667` à `2,399 µm`), les IC bootstrap stratifiés sont conditionnels aux régions/papyri observés et ne constituent pas une inférence populationnelle sur l'ensemble des rouleaux d'Herculanum.
3. **Suite logique (Cycle 2 — F1)** : le critère de poursuite G1 (`Δ ≥ +0,02` et borne basse `> 0`) n'est pas satisfait. Le protocole multi-régions (T20/T23/T33/T30/T34) est validé de bout en bout (`207/207` checks) et prêt à recevoir les modèles appris **F1** (T29 / T28 / T35 / T32) sur des régions vierges hors entraînement.

---

## Fichiers archivés

- [`scores.json`](scores.json) : scores globaux, par papyrus, par région et comptages par bloc (`block_counts`).
- [`uncertainty.json`](uncertainty.json) : 6 analyses bootstrap stratifiées préinscrites (3 comparaisons × 2 tailles de blocs).
- [`eval-log.txt`](eval-log.txt) : commandes exactes et sortie console brute de `evaluate` et `uncertainty`.
- [`audit-t34-report.json`](audit-t34-report.json) : rapport complet du certificat T34 (`207/207 checks passed`).
- [`frozen.json`](frozen.json) : gel inchangé issu de la PR #76.
