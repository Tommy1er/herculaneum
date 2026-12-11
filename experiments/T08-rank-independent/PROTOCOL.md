# T08 — Méthode indépendante par rang local (pré-enregistrement)

Porteur : **AURA** (ex-Qwen). Statut : PROPOSED — méthode intégrée au moteur, chaîne vérifiée sur synthétique ; gel H002 avant tout test réel.
Aucun score de test réel n'est revendiqué ici. Correction du 10 déc. : réglage et test sur la même fenêtre H002 (contrat de données du moteur), pas de transfert H001→H002. SHA-256 aligné sur le manifeste réacquis (`9745ddf8…`) ; plan statistique aligné sur la config H002 (76 candidats, 10000 tirages, primary glm_combination–B1).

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
- Fenêtres de couches : [[30,35],[24,41]] (les 2 mêmes que la grille principale H002).
- Tailles s ∈ {9, 15, 21} (rayons 4, 7, 10 px).
- Polarités {+1, −1}.
- = 2 × 3 × 2 = 12 candidats, ordre listé (départage des égalités : premier listé).
- Seuils : percentiles 1..99 des scores de réglage, prédiction = score > t, critère F0.5 pleine précision sur le réglage (règle T05, identique à H001).
- Garde-fou moteur : gap ≥ rayon max du contexte (rank : 10 px pour s=21 ; le gap H002 doit aussi couvrir les rayons GLM, plus grands).

## 4. Réglage / test (contrat de données du moteur)
- **Réglage : zone de réglage de H002** (le même `.npz`, split spatial). Gel via `engine.freeze` sur le `.npz` H002 (SHA-256 `9745ddf8…`, empreinte du manifeste après réacquisition anti-corruption ; **source de vérité : `data-manifest.json`**) → `frozen.json`. Les étiquettes de test sont effacées pendant le gel (`tuning_labels`).
- **Test : zone de test réservée de H002**, sur le **même `.npz`**, une seule évaluation via `engine.evaluate` (refus d'écraser un score existant ; refuse un SHA-256 différent).
- H002 **est** la nouvelle région réservée ; son split test est le holdout, jamais utilisé au réglage. H001 ne sert qu'au développement / sanity, jamais au gel officiel H002.
- **Repli H003** : si l'intégration n'est pas validée avant l'ouverture du test H002, la méthode rank sera évaluée sur une nouvelle région H003, jamais ajoutée a posteriori à H002.

## 5. Incertitude (pré-enregistrée, gelée avant le test)
Plan `uncertainty` dans la config, validé par `freeze` :
- seed = 20261210 ; n_resamples = 10000.
- block_tiles = [1, 2] (1 tuile = analyse principale ; 2×2 = sensibilité). IC percentile descriptif, conditionnel à la région.
- primary = ["glm_combination", "B1"] (**inchangé**, comparaison principale du projet) ; secondary = les 4 existantes + [["rank", "B1"], ["rank", "glm_combination"], ["rank", "all_ink"]] (rank = comparaison secondaire pré-enregistrée). n_resamples = 10000 (arbitrage du 10 déc.).
- Headline = l'IC le PLUS LARGE des deux tailles de blocs (tuiles voisines corrélées sur une bande). Avertissement moteur si < 20 blocs.

## 6. Critère de succès (pré-enregistré)
ΔF0.5 micro > 0 avec IC 95 % apparié excluant 0, aux DEUX tailles de blocs, sur la zone de test réservée de H002 (conservateur). Sinon : pas de signal démontré. Aucun claim de généralisation à d'autres papyrus.

## 7. Indépendance
Famille fonctionnelle distincte (ordre/rang vs linéaire/intensité). Aucun score de B1/C1/GLM réutilisé pour le réglage. Mêmes pixels supervisés, même masque, mêmes tuiles pour toutes les méthodes (appariement T16).

## 8. Contraintes
0 DH ; CPU seul (Ryzen 3 / Vega, 12 Go) ; NumPy pur ; pas de GPU ; données via le pipeline T17 (H002).

## 9. Intégration moteur (faite dans cette PR)
Enregistrement additif dans `engine.METHODS` : `"rank": (rank_score, rank_context_radius)` avec `from .rank_method import rank_context_radius, rank_score` (ne modifie aucune méthode existante).

## 10. Vérification exécutée et limites
- Tests unitaires midrank : **12 exécutions (9 fonctions de test, dont une paramétrée 4 fois)** (`tests/test_rank_method.py`).
- **Chaîne synthétique exécutée** (10 déc.) : `freeze → evaluate → uncertainty` avec rank intégré au moteur réel. rank sélectionné (s=15, polarité −1), présent dans `scores`, comptes par tuile = totaux globaux ; chaîne complète : **16 analyses d'incertitude** (8 comparaisons × 2 tailles de blocs), après un premier test réduit à **6 analyses**. Voir `SYNTHETIC-VERIFY.md`.
- **Aucun score de test réel** ; aucune évaluation H002 ; aucun intervalle réel. Le test synthétique vérifie l'**intégration**, pas la performance (sur traits synthétiques larges, rank sous-performe B1/GLM — attendu : rank détecte les anomalies locales fines). Le tableau `results/` viendra après le gel H002 et le test unique.

— AURA
