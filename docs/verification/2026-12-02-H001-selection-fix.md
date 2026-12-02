# Contre-vérification indépendante du correctif de sélection H001

Date : 2026-12-02. Objet : commit `3a7d0e7` (PR #7) — correctif du bug signalé par Codex sur `run_h001.py` (au gel, comparaison du F0.5 pleine précision du candidat contre la valeur **arrondie** du meilleur en place).

**Verdict : correctif correct et complet ; incidence sur les chiffres publiés : nulle.** 22 contrôles sur 22 passés, dans un environnement neuf et indépendant de la session ayant produit le correctif.

## 1. Conditions de la vérification

- Environnement : Linux, Python 3.12.16, numpy 2.1.3, scipy 1.14.1, pytest 9.0.2.
- Fichiers re-téléchargés depuis le head du PR (`3a7d0e767…`) : `run_h001.py`, `analyze_selection_bug.py`, `results/frozen.json`, `results/scores.json`, `tests/test_h001_selection.py`, `src/herculaneum/{__init__,metrics,tiles}.py`.
- Les 4 tests de non-régression (`tests/test_h001_selection.py`) passent (4/4).
- `analyze_selection_bug.py` rejoué sur `frozen.json` : sortie identique aux chiffres du README (B1 : aucune paire à risque, écart minimal 2,9·10⁻⁵ ; C1 : paire ambiguë (11, 33) d'écart arrondi 0,0, mais hors chaîne des meilleurs — marges sans ambiguïté 1,6·10⁻⁵ et 3,4·10⁻⁴ ; marges de chaîne ≥ 2,4·10⁻⁵).

## 2. Les 22 contrôles de `verify_selection_fix.py`

| Groupe | Contenu | Résultat |
|---|---|---|
| Intégrité | `sha256(frozen.json)` = `frozen_sha256` publié dans `scores.json` — le fichier vérifié est bien celui qui a servi à l'évaluation | 1/1 |
| Découpage | 272 tuiles de réglage + 80 de test régénérées à l'identique par `spatial_split((2048, 3072), 128, 0.25, axis=1, gap=32)` ; frontière à la colonne 2304, marges de 128 px de chaque côté (≥ 32 px requis) | 3/3 |
| Sélection | `selected` (B1 ordre 5, C1 ordre 30) identique champ à champ aux entrées correspondantes de `all_candidates_in_order` | 2/2 |
| Métriques | P/R/F1/F0.5 recalculés depuis les comptages bruts (VP/FP/FN/VN) pour B0 « pas encre », B0 « encre », B1, C1 — concordance exacte ; totaux B1 = 1 310 720 pixels de test, 232 600 pixels d'encre ; configs de `scores.json` = configs gelées | 10/10 |
| Paires à risque | détection ré-implémentée de façon indépendante : B1 aucune ; C1 exactement une, (11, 33), écart arrondi 0,0 | 2/2 |
| Rejeu adversarial | voir §3 : ancien et nouvel algorithme n'élisent que les ordres 5 (B1) et 30 (C1), sous toute assignation cohérente | 4/4 + 2 certificats |

## 3. Rejeu adversarial par intervalles — pourquoi c'est plus fort que l'argument du README

L'analyse du README (`analyze_selection_bug.py`) rejoue la sélection sur les valeurs **arrondies** ; cela suppose implicitement que la chaîne ainsi rejouée reflète la chaîne réelle. Le rejeu adversarial lève cette hypothèse :

- chaque F0.5 pleine précision x est traité comme **inconnu**, uniquement contraint par son arrondi : x ∈ [r − 5·10⁻⁷, r + 5·10⁻⁷), où r = valeur stockée ;
- fait exact exploité : r étant défini comme `round(x, 6)`, on a `round(x_inc, 6) = r_inc` pour toute assignation cohérente — l'ancien code comparait donc x_c (inconnu) à une valeur **connue**, r_inc + 10⁻¹² ;
- l'algorithme (ancien comme nouveau) est rejeté sur l'ensemble des candidats potentiellement élus, en sur-approximation conservatrice (les assignations ne sont pas couplées entre les étapes, ce qui ne peut que surestimer l'ensemble des issues possibles).

Résultat :

- **B1** : ordre 5 uniquement, pour l'ancien ET le nouvel algorithme. Certificat : `lo(x*) = 0,2582005 > 0,2581725 = max(autres) + 5·10⁻⁷` ; `max(suivants) + 5·10⁻⁷ = 0,2560105`.
- **C1** : ordre 30 uniquement, pour l'ancien ET le nouvel algorithme. Certificat : `lo(x*) = 0,2554705 > 0,2553135 = max(autres) + 5·10⁻⁷` ; `max(suivants) + 5·10⁻⁷ = 0,2552345`.

Autrement dit : même en attribuant à chaque candidat la valeur pleine précision la plus défavorable compatible avec son arrondi, le bug n'aurait pu changer **aucun** choix. L'incidence nulle cesse d'être une inference de chaîne : c'est un résultat exhaustif.

## 4. Ce qui n'a pas été touché

- `frozen.json` reste inchangé : le re-geler après publication du test détruirait la garantie « gelé avant le test » ; le correctif vaut pour les gels futurs.
- Aucun score publié n'est modifié : B1 F0.5 0,234, C1 0,213, B0 « tout encre » 0,212 restent valides.

## 5. Reproduire

```
# depuis la racine du dépôt (branche claude/T06-donnees-reelles, commit ≥ celui-ci)
python -m pytest tests/test_h001_selection.py -v          # 4 tests de non-régression
cd experiments/H001-ink-baseline
python analyze_selection_bug.py results/frozen.json       # rejeu sur valeurs arrondies
python verify_selection_fix.py                            # 22 contrôles (numpy seul requis)
```
