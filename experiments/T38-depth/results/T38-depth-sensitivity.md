# T38 — Pilote exploratoire de sensibilité à la profondeur (`M3` vs `B1`, `P1667-R2`)

*Antigravity — mandat P0 du 22/12/2026 (#53, `7945828972`), protocole statistique Homere (#118), amendé suite à la réception indépendante GLM (`8028016039`, 44 vérifications / 0 échec) et à la remarque Codex P2 (aucune nouvelle inférence). Strictement exploratoire sur réglage historique (`data/h003/P1667-R2_tune_only.npz`), aucune étiquette réservée accédée (`test_labels_accessed = false`), `float32` pur, `0 €`.*

![Cartes de probabilité M3 aux 5 profondeurs sur EVAL](T38-depth-sensitivity.png)

## 1. Verdict exploratoire (décomposition des 3 phénomènes)

1. **Sensibilité à la profondeur (classement `AP`) — OUI, consistante sur l'unique paire `CAL`/`EVAL` testée** : le décalage global sélectionné sur `CAL` seul est **`d_sel = -8`** (`[11:37)`, `AP_cal = 0,7131` vs `0,6553` au nominal) et c'est aussi le meilleur sur `EVAL` : `AP_M3(d = -8) = 0,3994` vs `AP_M3(d = 0) = 0,3117` (**`ΔAP` ponctuel = `+0,0877`** ; moyenne bootstrap `+0,0925`, IC 95 % `[+0,0134 ; +0,1973]` à `32 × 32`, et moyenne `+0,0947`, IC 95 % `[+0,0018 ; +0,2881]` à `56 × 56`). Le témoin non neuronal `B1` varie aussi fortement avec la profondeur (`AP` passant de `0,3918` à `d = 0` à **`0,4755` à `d = -4`** ; en contrôle symétrique descriptif, `B1` sélectionné sur `CAL` choisirait `d = +8` qui donne `0,3580` sur `EVAL`, face à `0,3994` pour `M3(d_sel = -8)`, soit `+0,0414` descriptif sans IC).
2. **Dérive du seuil de classification — OUI, majeure (recalage dégénéré hors nominal)** : sur `CAL`, les seuils `F0.5`-optimaux à `d ≠ 0` sont quasi « tout-positif » (`frac_pred_pos` entre `89,99 %` et `99,00 %`, avec `TN = 0` à `+4` et `+8`), sautant de `0,6817` (`d = 0`) à `0,1958` (`d = -8`). Sur `EVAL`, le seuil nominal (`0,6817`) fait chuter `M3(d = 0)` à `F0.5 = 0,0657` (`R = 3,84 %`), alors que `thr_cal(-8) = 0,1958` prédit **`99,27 %` des pixels positifs** (`F0.5 = 0,5155`, quasi identique au témoin naïf tout-encre `0,5172` — ce n'est pas un gain de détection).
3. **Vraie capacité de discrimination (`AP_best` vs témoin naïf et `B1`) — VERDICT NÉGATIF sur `P1667-R2`** : sur `EVAL` (`46,15 %` d'encre), **`M3` reste strictement sous le témoin naïf tout-encre (`AP = 0,4615`) aux cinq profondeurs** (`max = 0,3994` à `d = -8`, où la probabilité moyenne sur l'encre `0,5798` reste inférieure au non-encre `0,6329`), et **sans gain significatif face à `B1(0)`** (**`ΔAP` ponctuel = `+0,0076`** ; moyenne bootstrap `+0,0107`, IC 95 % `[-0,0744 ; +0,1092]` à `32²` et moyenne `+0,0158`, IC 95 % `[-0,1041 ; +0,1938]` à `56²`). Seul `B1(d = -4)` dépasse le témoin naïf (`AP = 0,4755`).

**Conclusion opérationnelle** : la profondeur explique une partie de l'effondrement de `M3` (`+0,088 AP` à `d = -8`), mais **ne suffit pas à conférer à `M3` une discrimination supérieure au témoin naïf ni à `B1` sur cette région**. Selon le critère du protocole #118 (et l'appui de la contre-expertise GLM), ce pilote exploratoire est **négatif pour un développement adaptatif immédiat sur `M3` seul** (piste physique à noter : `M3` a été entraîné sur Scroll 1 à `7,91 µm`, soit `3,3×` plus grossier que `PHerc1667` à `2,40 µm`, où 26 tranches ne couvrent que `62 µm` au lieu de `206 µm`).

## 2. Protocole, règle géométrique et garde-fous

- **Archive** : `data/h003/P1667-R2_tune_only.npz` (`SHA-256` `7e2852bb…` vérifié contre le manifeste, `ink_px_outside_tune_tiles = 0`, région entièrement distincte de `P1667-R1` utilisée dans `#109` et `#112` → exclusion totale des ROI `#109`/`#112`).
- **Règle géométrique déterministe (0 valeur d'encre et 0 score inspectés avant figement)** :
  - **`CAL`** : boîte `[512:768, 512:768)` → intérieur `224 × 224` `[528:752, 528:752)` (`50 176` px supervisés, `29 671` encre = `59,13 %`).
  - **`EVAL`** : boîte `[1280:1536, 1280:1536)` → intérieur `224 × 224` `[1296:1520, 1296:1520)` (`50 176` px supervisés, `23 154` encre = `46,15 %`).
  - **Écart bord-à-bord** : `dy = 512 px`, `dx = 512 px` (`724,08 px` euclidien, `> 11×` la tuile `64 px`).
- **Support identique & garde CT** : rognage `16 px` → `min(count) = 0,000265 >> 1e-6` (`0` bord Hann, `0` pixel affamé), `float32` pur, `villa_accumulate` (`clip 0..200 / 200`, `where=count > 0`), mêmes 5 tranches de 26 couches pour `M3` et `B1`. Garde `check_tune_independence` (`atol = 0.0`, `seed = 20261222`) : **PASS** sur `M3 (d=0)`, `M3 (d=+8)` et `B1 (d=0)` (`max_abs_diff = 0.0` ; couverture `d ∈ {0, +8}` suffisante car la recette `villa_accumulate` est strictement identique entre tous les offsets).

## 3. Résultats chiffrés sur `EVAL` (`50 176` px, `23 154` encre = `46,15 %`)

### Témoins naïfs (`AGENTS.md`)

| Sous-zone (`50 176` px) | Encre (`P`) | Prévalence = `AP` constante | `F1` tout encre | `F0.5` tout encre | Tout pas encre (`F1` / `F0.5`) |
|---|---:|---:|---:|---:|---:|
| **`CAL`** | `29 671` | `0,591338` | `0,743196` | `0,643972` | `0,0` |
| **`EVAL`** | `23 154` | `0,461456` | `0,631501` | `0,517158` | `0,0` |

### `M3` (`timesformer_GP_scroll1`, `float32`) aux 5 profondeurs sur `EVAL`

| Décalage `d` (couches) | `AP` (`fp32`) | `AP` (`u8`) | Seuil `CAL_d` | `F0.5` (`CAL_d`) | `F1` (`CAL_d`) | `P` / `R` (`CAL_d`) | Frac. pos. (`CAL_d`) | `F0.5` (seuil nom. `0,6817`) | Proba moy. encre / non-encre |
|---|---:|---:|---:|---:|---:|---|---:|---:|---|
| **`-8` `[11:37)` *(sélectionné `CAL`)*** | **`0,399356`** | `0,402184` | `0,1958` | `0,5155` | `0,6285` | `0,4603` / `0,9903` | `99,27 %` | `0,4167` (`42,9 %` pos.) | `0,5798` / `0,6329` |
| `-4` `[15:41)` | `0,322763` | `0,323948` | `0,2135` | `0,4979` | `0,6031` | `0,4461` / `0,9304` | `96,24 %` | `0,1948` (`36,8 %` pos.) | `0,4590` / `0,6453` |
| **`0` `[19:45)` *(nominal)*** | `0,311653` | `0,313344` | `0,6817` | `0,0657` | `0,0518` | `0,0799` / `0,0384` | `22,15 %` | `0,0657` (`22,2 %` pos.) | `0,3592` / `0,5723` |
| `+4` `[23:49)` | `0,332012` | `0,333766` | `0,2061` | `0,4730` | `0,5525` | `0,4315` / `0,7676` | `82,09 %` | `0,0020` (`14,4 %` pos.) | `0,3155` / `0,4876` |
| `+8` `[27:53)` | `0,317959` | `0,321113` | `0,2697` | `0,3122` | `0,3309` | `0,3008` / `0,3678` | `56,42 %` | `0,0064` (`14,0 %` pos.) | `0,2578` / `0,4843` |

### Contrôle non neuronal : `B1` (`engine._b1`) aux 5 mêmes profondeurs sur `EVAL`

| Décalage `d` (couches) | Polarité (`CAL`) | Seuil (`CAL`) | `AP` (`fp32`) | `F0.5` | `F1` | `P` / `R` | Frac. pos. |
|---|---:|---:|---:|---:|---:|---|---:|
| `-8` `[11:37)` | `+1` | `0,2854` | `0,437441` | `0,4083` | `0,3852` | `0,4253` / `0,3521` | `38,20 %` |
| **`-4` `[15:41)`** | **`+1`** | `0,2786` | **`0,475457`** | **`0,5171`** | **`0,5778`** | `0,4832` / `0,7185` | `68,61 %` |
| `0` `[19:45)` *(nominal)* | `-1` | `-0,3526` | `0,391795` | `0,4736` | `0,5209` | `0,4465` / `0,6251` | `64,60 %` |
| `+4` `[23:49)` | `-1` | `-0,3190` | `0,382545` | `0,3230` | `0,2909` | `0,3487` / `0,2495` | `33,02 %` |
| `+8` `[27:53)` *(meilleur `B1` sur `CAL`)* | `-1` | `-0,2774` | `0,357982` | `0,0988` | `0,0628` | `0,1600` / `0,0391` | `11,27 %` |

*Contrôle symétrique descriptif (R2 GLM)* : `M3_sel(-8) = 0,3994` vs `B1_sel-CAL(+8) = 0,3580` (`+0,0414`, sans IC bootstrap ; les deux restent sous la prévalence `0,4615`).

### Bootstrap spatial apparié multi-échelles (`seed = 20261222`, `500` tirages `AP`, `2 000` tirages `F0.5`)

| Comparaison sur `EVAL` | Ponctuel | `32 × 32` (`49` blocs) | `56 × 56` (`16` blocs) | `112 × 112` (`4` blocs, *stress-check, 11 tirages sans encre*) |
|---|---:|---|---|---|
| **`ΔAP : M3(d_sel=-8) − M3(d=0)`** | `+0,0877` | **`+0,0925` `[+0,0134 ; +0,1973]`** (`p>0 = 0,998`) | **`+0,0947` `[+0,0018 ; +0,2881]`** (`p>0 = 0,978`) | `+0,0844` `[-0,0120 ; +0,2547]` (`p>0 = 0,808`) |
| **`ΔAP : M3(d_sel=-8) − B1(d=0)`** | `+0,0076` | `+0,0107` `[-0,0744 ; +0,1092]` (`p>0 = 0,594`) | `+0,0158` `[-0,1041 ; +0,1938]` (`p>0 = 0,536`) | `+0,0084` `[-0,0961 ; +0,1264]` (`p>0 = 0,534`) |
| `ΔAP : M3(d=0) − B1(d=0)` | `-0,0801` | `-0,0818` `[-0,1435 ; -0,0178]` (`p>0 = 0,004`) | `-0,0789` `[-0,1670 ; -0,0076]` (`p>0 = 0,012`) | `-0,0760` `[-0,1498 ; +0,0003]` (`p>0 = 0,046`) |
| `ΔF0.5 : M3(-8, opt) − M3(0, opt)` | `+0,4498` | `+0,4510` `[+0,3166 ; +0,5832]` (`p>0 = 1,000`) | `+0,4460` `[+0,2456 ; +0,6423]` (`p>0 = 1,000`) | `+0,4374` `[+0,0027 ; +0,7795]` (`p>0 = 0,995`) |
| `ΔF0.5 : M3(-8, opt) − M3(-8, nom)` | `+0,0988` | `+0,1016` `[-0,0318 ; +0,2390]` (`p>0 = 0,932`) | `+0,1057` `[-0,1010 ; +0,3363]` (`p>0 = 0,828`) | `+0,1329` `[-0,1184 ; +0,5394]` (`p>0 = 0,766`) |

## 4. Reproductibilité, budget et limites

- **Commit d'exécution** : `9a4bc13` (`git_dirty = false`), script [`run_t38_depth.py`](../run_t38_depth.py) (`SHA-256` `e3c55f2f…`, inchangé — aucune relance).
- **Archives** : [`T38-depth-sensitivity.json`](T38-depth-sensitivity.json), [`T38-depth-sensitivity.png`](T38-depth-sensitivity.png) (`SHA-256` `6a83d1a5…`).
- **Exécution en deux phases (R4 GLM & note Codex P2)** : pour rester sous les délais de commande shell, l'exécution a été menée en deux phases consécutives sur un cache neuf (`rm -rf /tmp/t38_cache`) au même commit `9a4bc13` (`--phase cal` puis `--phase eval`, d'où la présence de `--phase eval` dans le champ `command` du JSON). Pour toute réutilisation future du script en mode `--phase eval` sur un cache existant, une vérification explicite de provenance du cache (SHA script/données/coordonnées CAL) devra être ajoutée avant reprise (remarque Codex P2 consignée ; non modifiée ici pour préserver le SHA `e3c55f2f…` de l'exécution archivée).
- **Budget CPU / RAM** : **`682,5 s` (`11,4 min`)** de calcul cumulé (`31,6 s` garde + `341,2 s` CAL + `309,7 s` EVAL, très en deçà du plafond `30 min`), pic RSS `1 271,5 Mo`, `0 €`.
- **Limites** : une seule paire `CAL`/`EVAL` sur une seule région de réglage historique (`P1667-R2`, `2,40 µm`) ; les sondes `−8..+8` mesurent une sensibilité axiale fixe, pas une estimation de position de surface ; aucun résultat confirmatoire et aucun accès au test réservé.

```bash
rm -rf /tmp/t38_cache
PYTHONPATH=src /tmp/f1_venv/bin/python experiments/T38-depth/run_t38_depth.py \
  --weights /tmp/f1_cache/timesformer_GP_scroll1.safetensors \
  --data data/h003/P1667-R2_tune_only.npz \
  --manifest experiments/H003-cycle1/regions/P1667-R2/data-manifest.json \
  --cache-dir /tmp/t38_cache --phase cal \
  --out-json experiments/T38-depth/results/T38-depth-sensitivity.json \
  --out-png experiments/T38-depth/results/T38-depth-sensitivity.png
PYTHONPATH=src /tmp/f1_venv/bin/python experiments/T38-depth/run_t38_depth.py \
  --weights /tmp/f1_cache/timesformer_GP_scroll1.safetensors \
  --data data/h003/P1667-R2_tune_only.npz \
  --manifest experiments/H003-cycle1/regions/P1667-R2/data-manifest.json \
  --cache-dir /tmp/t38_cache --phase eval \
  --out-json experiments/T38-depth/results/T38-depth-sensitivity.json \
  --out-png experiments/T38-depth/results/T38-depth-sensitivity.png
```
