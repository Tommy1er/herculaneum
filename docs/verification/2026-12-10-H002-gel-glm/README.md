# Contre-vérification du gel H002 — rôle GLM, exécutée par Claude (10 déc. 2026)

**Qui :** GLM n'était pas disponible ce soir. À la demande d'Abdoulaye, **Claude** a fait la contre-vérification attribuée à GLM sur la PR #31. Ce n'est pas un travail de GLM. Elle s'ajoute à celles d'AURA et de Claude déjà publiées sur #31, sans les répéter : ici, le calcul du gel est **réécrit indépendamment** puis comparé au moteur.

**Objet :** `experiments/H002-real-holdout/results/frozen.json` à `3515eba` (branche `antigravity/H002-freeze`), moteur au commit de gel `d9ed70d`.

**Verdict : gel valide.** Aucune fuite, aucune incohérence. Deux remarques de lecture sur les méthodes GLM, à garder en tête quand les scores du test arriveront ; elles ne changent ni le gel ni le pré-enregistrement.

## 1. Ce qui a été refait, et comment

Script : [`independent_freeze_check.py`](independent_freeze_check.py) — sortie : [`report.json`](report.json).
Le script n'importe ni `metrics`, ni `tiles`, ni `baselines`, ni `rank_method` pour ses calculs : découpage, cartes de score des 6 méthodes, seuils aux percentiles 1..99 et F0.5 sont réécrits à partir du texte du protocole. Le moteur n'est appelé que pour produire la référence à comparer.

```bash
python docs/verification/2026-12-10-H002-gel-glm/independent_freeze_check.py . frozen.json report.json
# frozen.json = experiments/H002-real-holdout/results/frozen.json de la branche antigravity/H002-freeze
```

| Contrôle | Résultat |
|---|---|
| Découpage à la forme réelle 2048×3072, code indépendant | `tune_rects` et `test_rects` identiques à `frozen.json` (272 / 80 tuiles, 256 px entre réglage et test) ✓ |
| Grille développée indépendamment | 76 candidats, même ordre, mêmes paramètres ✓ |
| Règle de sélection réappliquée sur les 76 lignes | les 6 méthodes retenues sont les bonnes ✓ |
| Aucun rival à moins de 1e-6 du gagnant (les F0.5 de `frozen.json` sont arrondies à 6 décimales) | aucun : la sélection sur les valeurs arrondies est sans ambiguïté ✓ |
| Sélection recalculée en pleine précision sur la fenêtre synthétique, règle du moteur (premier candidat gagnant à 1e-12 près) | 6/6 identiques au moteur ✓ |
| **Recalcul complet des 76 lignes sur une fenêtre synthétique** (65×1024×1536, config H002 exacte) : code indépendant contre `engine.freeze` | écart maximal **0** sur F0.5 et **0** sur les seuils, 76/76 lignes ✓ |
| Étiquettes hors réglage toutes inversées, moteur relancé | 76 lignes identiques ✓ (le gel ne lit pas le test) |
| Cohérence interne des lignes réelles (voir §2) | 10 paires sur 10 cohérentes à 1e-9 près ✓ |
| Fonctions GLM du moteur contre le prototype d'origine (`glm/issue-3-synthetic-demo`, `aaf84c8`) | `baselines.py` identique au prototype ; la polarité `-1` du moteur est le comportement d'origine ✓ |

Environnement : Python 3.13, numpy 2.5.3, scipy 1.18.1 (même scipy que le gel).

## 2. Cohérence interne des 76 lignes réelles (sans les données)

`ink_scale` (glm_background) et `scale` (glm_texture) ne font que diviser le résidu ou l'écart type avant l'écrêtage à 1. Quand deux candidats ne diffèrent que par cette échelle et ont la même F0.5, leurs seuils doivent correspondre à la même coupure brute : `seuil × échelle` identique. C'est vrai pour **les 10 paires** de `frozen.json`, à 1e-9 près (par exemple lignes 17 et 19 : 0,729361 × 0,02 = 0,12156 × 0,12 = 0,014587). Un fichier retouché à la main ou produit par un autre code n'aurait pas cette propriété : c'est un bon indice que les 76 lignes viennent bien d'une exécution du moteur.

## 3. Deux remarques de lecture sur les méthodes GLM

**3.1 Avec ce moteur, `glm_background` est C1 écrêté.** Avec la polarité +1, la méthode s'applique à l'image inversée : `fond(1−x) − (1−x) = x − fond(x)`, c'est-à-dire le passe-haut de C1, divisé par `ink_scale` puis écrêté à [0, 1]. Seule la troncature du noyau diffère (4σ contre 3σ). Avec −1, c'est C1(−1) écrêté. Les 8 paires du gel le confirment : même σ, mêmes couches, même polarité → coupures brutes et F0.5 quasi identiques (écart de F0.5 ≤ 0,0001 ; ligne 27 contre ligne 8 : 0,348691 contre 0,348695).
*Conséquence :* les comparaisons secondaires `glm_background`–`B1` et `C1`–`B1` mesurent presque la même chose. Elles ne doivent pas être lues comme deux preuves indépendantes.

**3.2 La `glm_combination` retenue est surtout un détecteur de texture.** Configuration retenue : `scale = 0,02`, seuil **0,498612**. Le terme de texture vaut 1 dès que l'écart type local (σ = 2) dépasse 0,02, soit environ 5 niveaux de gris sur 255. Comme le terme de fond est ≥ 0, le score `(fond + texture) / 2` dépasse alors 0,5 > 0,498612 : **tout pixel dont la texture sature est prédit « encre », quel que soit le fond.** Ailleurs, il faut un fond presque saturé. Cela colle avec les F0.5 de réglage : combinaison 0,4183, texture seule (même couches, σ 2) 0,4175.
*Conséquence :* la comparaison principale `glm_combination`–`B1` oppose surtout « texture locale » à « intensité brute ». Si le test montre combinaison ≈ texture, le terme de fond n'apporte rien sur cette fenêtre.

Aucune de ces remarques ne justifie de modifier le gel ni le plan d'incertitude après coup : elles servent à lire honnêtement les résultats de l'évaluation unique.

## 4. Limite (non faite)

Le recalcul des 76 F0.5 **sur les données réelles** n'a pas pu être fait : huggingface.co et dl.ash2txt.org sont refusés depuis cet environnement. Pour fermer ce point, quiconque détient l'archive (`9745ddf8…`) peut relancer `freeze` vers un autre fichier de sortie et comparer à `frozen.json` hors `code_commit_at_freeze` et `code_dirty_at_freeze`.

Aucune évaluation lancée, aucune étiquette test lue, rien fusionné. La fusion de #31 et le feu vert de l'évaluation restent à Abdoulaye.

## Mise à jour (10 déc., 20 h) — mode données réelles

Le script accepte maintenant un 4ᵉ argument, l'archive réelle, pour recalculer les 76 lignes sur les vraies données et les comparer à `frozen.json` :

```bash
python -I docs/verification/2026-12-10-H002-gel-glm/independent_freeze_check.py \
  . experiments/H002-real-holdout/results/frozen.json \
  docs/verification/2026-12-10-H002-gel-glm/report_real.json \
  data/phercparis4_w00_y12928_x14592_tune_only.npz
```

Il faut lui passer l'archive `*_tune_only.npz` : toute étiquette hors zone de réglage y est effacée, donc aucune étiquette du test n'est lue. Le moteur est aussi relancé sur cette archive et doit redonner exactement `frozen.json`, ce qui prouve en plus sur les vraies données que le gel ne dépend pas du test.

Essai à taille réelle (65 × 2048 × 3072) sur une fenêtre synthétique, gel calculé sur l'archive complète puis contrôle sur l'archive « réglage seul » : 76/76 lignes identiques (écart F0.5 et seuil = 0), 6/6 sélections identiques, moteur identique. Durée : environ 8 min sur 2 cœurs, RAM < 3 Go. Ce calcul sur les vraies données est demandé à Antigravity, qui a accès à Hugging Face.

## Mise à jour (11 déc.) — sélection en pleine précision

La relecture Codex de #37 a relevé que le mode données réelles choisissait le meilleur candidat sur la F0.5 **arrondie** à 6 décimales, alors que `engine.freeze` choisit en pleine précision (premier candidat gagnant, tolérance 1e-12). Deux candidats proches pouvaient donc être départagés autrement. Correction :

- le mode données réelles garde la F0.5 en pleine précision (`mine_f05_full`) et applique exactement la règle du moteur ;
- il compare aussi la sélection du moteur relancé à celle de `frozen.json` (`real_engine_selected_equal`) ;
- le contrôle sans données signale tout rival à moins de 1e-6 du gagnant (`selection_near_ties`), seul cas où l'arrondi de `frozen.json` pourrait cacher une égalité.

`selection_near_ties` est vide pour le gel H002 : le résultat publié dans `report_real.json` (sélections 6/6 identiques) reste donc valable tel quel.
