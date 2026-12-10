# T08 — Méthode indépendante par rang local (pré-enregistrement)

Porteur : **AURA** (ex-Qwen). Statut : PROPOSED — gel avant tout test sur la région réservée T17.
Aucun score de test n'est revendiqué ici. Ce document fixe la méthode et le protocole AVANT l'arrivée des données T17.

## 1. Hypothèse
H-T08 : l'encre produit une anomalie de rang local persistante — un pixel d'encre est systématiquement plus sombre (ou plus clair) que son voisinage spatial, à travers une fenêtre contiguë de couches. Famille non paramétrique (statistiques d'ordre), distincte de B1 (intensité brute), C1 (passe-haut gaussien) et des baselines GLM (soustraction de fond / énergie de texture).

## 2. Méthode (figée)
Entrée : image moyenne des couches [z0, z1) remise dans [0,1] par 1/255 (même entrée que les autres méthodes, `engine.layer_mean01`).
- Rang local médian (midrank) sur voisinage carré s×s : r(i,j) = (nb voisins < x + 0.5·nb voisins == x) / (s²−1), pixel centre exclu, bord en réflexion.
- Score = r si polarité +1 (encre plus claire), 1−r si polarité −1 (encre plus sombre). Convention identique à B1/C1.
- Propriété définissante : invariant à toute transformation monotone stricte d'intensité (aucune normalisation d'intensité, aucun filtrage linéaire). Robuste aux valeurs aberrantes et aux égalités (uint8).
- Comme toute méthode de contraste local, répond aux anomalies locales (traits fins) ; une grande région uniforme donne r=0.5.
- Code : `src/herculaneum/rank_method.py` (NumPy pur, CPU, déterministe, sans RNG). Rayon de contexte = (s−1)/2 px.

## 3. Grille de candidats (figée a priori)
- Fenêtres de couches : les 5 mêmes fenêtres que H001 (à reprendre de `frozen.json` H001 au gel).
- Tailles s ∈ {9, 15, 21} (rayons 4, 7, 10 px).
- Polarités {+1, −1}.
- = 5 × 3 × 2 = 30 candidats, ordre listé (départage des égalités : premier listé).
- Seuils : percentiles 1..99 des scores de réglage, prédiction = score > t, critère F0.5 pleine précision sur le réglage (règle T05, identique à H001).
- Garde-fou moteur : gap ≥ rayon max = 10 px (H001 gap 32 px satisfait).

## 4. Réglage / test
- Réglage : tuiles de réglage H001 (autorisé). Gel via `engine.freeze` → `frozen.json` (SHA-256 des données, commit, config, sélection). Les étiquettes de test sont effacées pendant le gel (`tuning_labels`).
- Test : UNIQUEMENT la région réservée T17, une seule évaluation via `engine.evaluate` (refus d'écraser un score existant). Aucune évaluation T17 avant livraison T17.

## 5. Incertitude (pré-enregistrée, gelée avant le test)
Plan `uncertainty` dans la config, validé par `freeze` :
- seed = 20261210 ; n_resamples = 10000.
- block_tiles = [1, 2] (1 tuile = analyse principale ; 2×2 = sensibilité). IC percentile descriptif, conditionnel à la région.
- primary = ["rank", "all_ink"] ; secondary = [["rank", "B1"], ["rank", "C1"], ["rank", "glm_background"]].
- Headline = l'IC le PLUS LARGE des deux tailles de blocs (tuiles voisines corrélées sur une bande). Avertissement moteur si < 20 blocs.

## 6. Critère de succès (pré-enregistré)
ΔF0.5 micro > 0 avec IC 95 % apparié excluant 0, aux DEUX tailles de blocs, sur la région réservée T17 (conservateur). Sinon : pas de signal démontré. Aucun claim de généralisation à d'autres papyrus.

## 7. Indépendance
Famille fonctionnelle distincte (ordre/rang vs linéaire/intensité). Aucun score de B1/C1/GLM réutilisé pour le réglage. Mêmes pixels supervisés, même masque, mêmes tuiles pour toutes les méthodes (appariement T16).

## 8. Contraintes
0 DH ; CPU seul (Ryzen 3 / Vega, 12 Go) ; NumPy pur ; pas de GPU ; données via H001 existant + pipeline T17.

## 9. Intégration moteur (suivi trivial)
Enregistrement additif dans `engine.METHODS` : `"rank": (rank_score, rank_context_radius)` avec `from .rank_method import rank_score, rank_context_radius` (2 lignes ; ne modifie aucune méthode existante).

## 10. Ce qui n'est PAS revendiqué
Aucun score de test ; aucune évaluation T17 ; aucun intervalle réel. Tests unitaires exécutés localement : 8/8 (voir `tests/test_rank_method.py`). Le tableau de scores `results/` viendra après T17 (livrable T08).

— AURA
