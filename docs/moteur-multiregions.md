# Moteur multi-régions (T20, H003)

Code : `src/herculaneum/multiregion.py`, script `scripts/run_multiregion.py`, tests `tests/test_multiregion.py`.
Le moteur mono-fenêtre (`engine.py`, H001/H002) **n'est pas modifié** : le moteur multi-régions réutilise ses méthodes, rayons de contexte, cartes de score, grille de seuils et métriques.

## Ce qu'il fait

1. **Plusieurs régions, plusieurs papyri.** Chaque région a un identifiant stable (`region_id`), un papyrus (`papyrus_id`), un fichier `.npz` (même format que H002) et son SHA-256. `min_papyri` (2 pour H003) est vérifié.
2. **Gel commun sur le réglage seul.** Une seule configuration et un seul seuil par méthode pour toutes les régions. Les étiquettes hors tuiles de réglage sont effacées avant la sélection : changer toutes les étiquettes de test ne change pas le gel (testé).
3. **Pondération préinscrite** (`selection.weighting`, à fixer par T22 avant le gel) :
   - `pooled` : F0.5 micro des TP/FP/FN additionnés sur toutes les régions (une grande région pèse plus ; avec une seule région, c'est exactement le moteur H002) ;
   - `region` : moyenne des F0.5 par région (chaque région pèse autant) ;
   - `papyrus` : F0.5 micro par papyrus, puis moyenne sur les papyri.
   Les seuils candidats sont les percentiles 1..n des scores de réglage de toutes les régions réunies.
4. **Évaluation unique pour l'ensemble.** `evaluate` exige toutes les régions gelées, dans l'ordre, et aucune autre ; vérifie chaque SHA-256, les tuiles, le repère et l'origine (`frame`, `origin_yx`) ; écrit un seul fichier de résultat, jamais réécrit. On ne peut pas noter une région, puis une autre.
5. **Résultats auditables.** Par région, par papyrus, agrégé (pondération gelée) et cumulé ; comptes TP/FP/FN/TN par tuile et par région (`block_counts.regions`), qui se recomposent en totaux (vérifié dans le code). AP tie-aware par région et cumulée.
6. **Bootstrap apparié intra-région.** `uncertainty` tire les blocs avec remise **à l'intérieur de chaque région** : chaque rééchantillon garde la composition par région du test. La statistique est la différence de F0.5 selon la pondération (`uncertainty.weighting`, par défaut celle de la sélection). Tout (graine, nombre de tirages, tailles de blocs, comparaisons) vient du gel.

## Garde-fous (refus explicites)

- `region_id` dupliqué, même fichier de données (SHA) utilisé deux fois, moins de `min_papyri` papyri ;
- papyrus présent en test sans pixel de réglage supervisé, ou moins de `min_papyri` papyri ayant **à la fois** des pixels de réglage et de test supervisés (règle T22, décidée sur la géométrie et le masque de supervision seuls, sans lire d'étiquette d'encre ; revérifié par `evaluate` avant tout score) ;
- fichier absent (message qui nomme la région), SHA différent ;
- découpage en bande : `gap` < plus grand rayon de contexte (règle H001/H002), et jamais moins de 1 px même pour une grille sans contexte (B1 seul, rayon 0) : pas de pixels voisins entre réglage et test (AGENTS.md) ; même plancher pour les tuiles explicites et entre régions ;
- tuiles explicites (`tune_rects_yxyx`, `test_rects_yxyx`) : tuiles de taille `tile`, dans la fenêtre, sans chevauchement, et toute tuile de réglage à au moins **2 × rayon** de toute tuile de test. Elles permettent une région réglage seul ou test seul ;
- géométrie connue (`frame` + `origin_yx`) : deux régions d'un même repère ne se chevauchent pas, et aucune tuile de réglage n'est à moins de 2 × rayon d'une tuile de test, toutes régions du repère confondues ;
- deux régions d'un même papyrus sans repère commun : **signalé** (« geometry not checkable »), à contrôler dans l'audit des manifestes T23 ;
- pondération `region` ou `papyrus` avec une région de réglage sans encre annotée : refus (la déclarer test seul, ou passer en `pooled`).
- pondération `papyrus` (contrat T22, #61) : chaque papyrus doit avoir de l'encre annotée en réglage **et** des tuiles de test, sinon refus. Une région peut rester test seul si une autre région du même papyrus porte le réglage.

## Compatibilité H002

- Une seule région + `pooled` : sélection, seuils, comptes par tuile, AP et intervalles bootstrap identiques au moteur mono-fenêtre (test `test_one_region_reproduces_the_single_window_engine`).
- Les intervalles publiés de H002 (`experiments/H002-real-holdout/results/uncertainty.json`) sont recalculés à l'identique à partir des seuls comptes par tuile publiés, **sans relire les données ni les étiquettes de test** (test `test_h002_published_uncertainty_replayed_from_stored_counts`).

## Exemple de configuration

```json
{
  "experiment": "H003-cycle1",
  "min_papyri": 2,
  "selection": {"weighting": "pooled"},
  "threshold_percentiles": 99,
  "split": {"tile": 128, "test_fraction": 0.25, "axis": 1, "gap": 40},
  "regions": [
    {"region_id": "PA-R1", "papyrus_id": "PA", "data_file": "pa_r1.npz", "data_sha256": "<64 hex>",
     "frame": "PA/<segment>", "origin_yx": [0, 0]},
    {"region_id": "PB-R1", "papyrus_id": "PB", "data_file": "pb_r1.npz", "data_sha256": "<64 hex>"}
  ],
  "grid": [
    {"method": "B1", "layers": [[30, 35]], "params": {"polarity": [1, -1]}},
    {"method": "glm_norm_contrast", "layers": [[30, 35]], "params": {"polarity": [-1, 1]}}
  ],
  "uncertainty": {"seed": 20261215, "n_resamples": 10000, "block_tiles": [1, 2],
                  "primary": ["glm_norm_contrast", "B1"], "secondary": [["B1", "all_ink"]]}
}
```

Les valeurs ci-dessus sont un exemple de format : la pondération, les couches, la grille, la graine et les comparaisons sont fixées par le pré-enregistrement T22, pas ici.

## Alignement sur le contrat T22 (#61, `e8b06a3`)

Le gabarit `experiments/H003-cycle1/config.template.json` de #61 est copié dans `tests/h003_t22_config_template.json` (un test vérifie l'égalité dès que #61 est fusionnée). Avec trois régions synthétiques sur deux papyri (volumes 65 plans), il passe tel quel `freeze` → `evaluate` → `uncertainty` : 4 candidats B1 et 4 candidats G1, une configuration et un seuil par méthode pour tous les papyri, pondération `papyrus` en sélection et en incertitude, primaire G1−B1 à 128 px, sensibilité 256 px, secondaires G1−tout-encre et B1−tout-encre, 10 000 tirages, graine 20261215. Le gel est invariant à des mutations des étiquettes **et** des voxels de la bande de test (le moteur charge le NPZ entier ; c'est un masquage logiciel, pas un cloisonnement physique de l'archive test).

Points du contrat qui ne demandent pas de changement du moteur : B1 sans division par 255 (transformation monotone, mêmes prédictions ; seuls les seuils gelés changent d'échelle) ; F0,5 = 0 si dénominateur nul (convention conservée).

Point à trancher par T22 : le contrat demande `gap >= 40` et une distance entre supports réglage/test `>= 2 × 24 px`. En découpage en bandes, le moteur vérifie `gap >= rayon` (24 px, suffisant pour que le gel ne lise pas la bande de test) ; un `gap` de 40 px est accepté mais vaut moins que 2 × 24 = 48 px. Si la règle 2 × rayon doit aussi s'appliquer aux bandes, il faut `gap >= 48` dans la config (ou une option du moteur, à demander).

## Archives « réglage seul » (T23, #64)

T23 livre pour chaque région deux archives : l'archive complète (`data_file`, `data_sha256`) et une archive réglage seul (`*_tune_only.npz`) où l'encre est mise à zéro hors des tuiles de réglage. Le gel doit lire la seconde, l'évaluation la première ; jusqu'ici le moteur gelait et évaluait la même archive (même empreinte exigée), ce qui rendait ce schéma impossible.

Les régions peuvent maintenant déclarer `tune_data_file` et `tune_data_sha256` (les deux ou aucun, et pour toutes les régions ou aucune ; fichier et empreinte distincts de l'archive complète et des autres régions). Dans ce cas :

- `freeze` refuse les archives complètes et exige les archives réglage seul (`load_regions(config, dossier, "tune")`) ; il refuse une archive réglage seul qui porte de l'encre hors des tuiles de réglage (autre découpage, ou mauvais fichier) ;
- `frozen.json` enregistre pour chaque région les deux empreintes, après avoir vérifié que l'archive chargée est bien celle que déclare la config, (`data_sha256` de l'archive complète, `tune_data_sha256`) et `archive_at_freeze` ;
- `evaluate` lit les archives complètes **et** les archives réglage seul gelées, et refuse si le volume ou la supervision diffèrent, ou si l'encre diffère sur les tuiles de réglage : l'archive complète doit être l'archive gelée plus les seules étiquettes test ;
- la CLI charge l'archive qu'il faut à chaque étape, sans option nouvelle.

Sans ces clés, rien ne change (masquage logiciel sur l'archive complète). Un test vérifie que la sélection et les scores sont identiques dans les deux modes sur données synthétiques.

## Ordre d'exécution (inchangé)

`check` (aucune étiquette de test lue) → `freeze` → **commit de `frozen.json`** → autorisation distincte du directeur → `evaluate` (une fois) → `uncertainty` → audit indépendant (T34, sans importer ce module).

## Audit indépendant (T34, `scripts/audit_multiregion.py`)

L'auditeur ne charge pas ce module. Trois modes :

- **gel (T33, avant toute évaluation)** : `--frozen F --freeze-only --data-dir D`. Le script recalcule le gel à partir des seules étiquettes de réglage : grille, seuils aux centiles 1..n, F0,5 sous la pondération gelée, règle d'égalité. Il vérifie aussi la géométrie dans chaque région et entre régions d'un même `frame` (fenêtres disjointes, réglage/test à au moins max(2 × rayon, 1 px)), recalcule les notes « no common frame » et la couverture par papyrus, et affiche l'empreinte SHA-256 du gel. Il ne garde aucune étiquette de test en mémoire.
- **certificat (après T30)** : `--frozen F --scores S --uncertainty U --data-dir D`. Il fait tout ce qui précède, puis recalcule l'évaluation et le bootstrap. Le bootstrap repart des comptes par tuile **recalculés**, jamais des comptes publiés. Sans `uncertainty.json`, l'audit échoue.
- **partiel** : `--scores S --partial`. Il vérifie les comptes sans incertitude. Le rapport l'annonce comme « not a certificate ».

Le schéma est strict : une entrée publiée par région et par méthode, sans doublon ni identifiant inconnu, et des comptes en entiers JSON (un `1.0` ou un `true` est refusé). Le recalcul du gel relance toutes les cartes de score sur les tuiles de réglage, donc il coûte autant qu'un `freeze`.

## Limites

- Les seuils sont communs à toutes les régions : si l'échelle d'intensité diffère fortement d'un papyrus à l'autre, une méthode non normalisée (B1) peut être désavantagée ; c'est précisément ce que G1 (`glm_norm_contrast`) prétend corriger, et c'est une question pour T22, pas pour le moteur.
- Avec peu de blocs dans une région, sa contribution varie peu dans le bootstrap : `check` le signale.
- Le contrôle de chevauchement entre régions dépend de la géométrie déclarée (`frame`, `origin_yx`) par T23 ; sans elle, le moteur ne peut que signaler.
- Testé sur données synthétiques uniquement ; aucune donnée H003 réelle n'a été lue.
