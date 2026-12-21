# Protocole statistique avant/après Hann + micro-A/B F1 (Homere)

Mandat sprint 20–27/12 : comparaison statistique avant/après (correctif Hann) + protocole F1 exploratoire. Non gelé, aucun test réservé, aucun classement au test.

## 1. Mécanisme du défaut Hann (reproduit numériquement)

`villa_reduce` : `result = pred / clip(count, 1e-6, None)`. `count` = poids Hann cumulé × validité. Aux pixels où **0 < count < 1e-6** (bord extérieur, couverture Hann quasi nulle), le plancher 1e-6 **gonfle le dénominateur** → `pred/1e-6` réduit artificiellement la probabilité (50 % → ~0 %). Reproduit : **148 px** affectés sur tuile 64×64 (prob constante 0,5), amplitude uint8 max **127**, médiane **77**, localisation **bord** (distance 1 au bord). Centre (count élevé) intact.

**Correctif** : diviser par `count` réel où `count > 0` (préserver la probabilité), `0` où `count == 0` ; pas de plancher qui gonfle le dénominateur.

## 2. Comparaison avant/après (matérialité sur carte réelle)

Contrôle : **mêmes poids M3, même précision float32** (bf16 analysé séparément, cf §4), mêmes tuiles/stride, même ROI de **réglage historique autorisée** (labels admissibles seulement ; #3057 non résolu → 0009B/0841/0500P2 exploratoires, pas confirmatoires).

Mesures avant (Villa) vs après (correctif) :
- **n pixels affectés** (0<count<1e-6) + fraction de la carte ; avec overlap (stride 16, tile 64), seul le **bord extérieur** est affecté (count intérieur élevé).
- **Amplitude** : distribution |uint8_avant − uint8_après| (max, médiane, p95).
- **Localisation** : distance au bord ; les pixels affectés sont-ils porteurs d'encre (si labels admissibles) ?
- **Métriques** : F0.5 / AP / F1 / rappel / précision avant vs après (sur labels admissibles).
- **Coût** : temps/RSS du correctif (négligeable attendu).

**Critère de matérialité** : si le changement de métrique est **inférieur au bruit d'échantillonnage** (IC bootstrap apparié sur les blocs de réglage) et que les pixels affectés sont au bord sans encre → défaut **circonscrit** (bord, faible confiance), publier constat seulement si utile. Si changement significatif et pixels porteurs d'encre → patch minimal + régression + image comparative + commandes + SHA + limites, soumission après revue humaine directeur. **Ne pas prétendre gain de lecture sans preuve.**

## 3. Micro-A/B F1 exploratoire (sans attendre #3057)

- ROI de **réglage historique autorisée**, **float32 fixé** (bf16 séparé), même support, mêmes seuils (centiles 1..99 réglage), métriques AP/F0.5/F1/rappel/précision + tout-encre/tout-pas-encre.
- **Aucun classement au test**, aucun gel confirmatoire (#3057 bloque le confirmatoire).
- **Dimensionnement après variance appariée du réglage** (pas sur test) ; bootstrap apparié par blocs, IC95 ; primaire F1−B1, secondaire F1−tout-encre.
- Estimand restreint aux fenêtres admissibles couvertes (biais de sélection ink-rich consigné, dossier #53) ; vérité-terrain algorithmique (auto_grown) = limite d'interprétation.

## 4. bf16 séparé (effet majeur)

**38,6 % des pixels modifiés** sur synthétique avec vrais poids M3 (≫ estimation 6–7 % initiale). **Chiffre CITÉ de #103 (mesure Antigravity, non reproduite dans #106)** : `experiments/T35-benchmark-F1/results/T35-villa-recipe-parity-m3.json` (PR #103, tête b91e85a6), commande §6 de `docs/T35-recette-Villa.md`, poids `scrollprize/timesformer_GP_scroll1` SHA-256 `490a98f9…`, `torch 2.15.0+cpu`, 6954/18000 px uint8 modifiés ±2, max_abs prob 0,006047, mean_abs 0,001763, 110 s/35 tuiles. #106 ne reproduit QUE le synthétique (poids déterministes `pooled_logits`) ; la mesure vrais poids M3 est archivée par #103. Effet de précision **potentiellement dominant** sur l'effet Hann. Analyser **séparément** : float32 = référence ; bf16 = variante ; quantifier l'impact métrique bf16 vs float32 (même support). Ne pas confondre effet Hann et effet précision. Fixer float32 pour la comparaison A/B principale ; bf16 en sensibilité documentée.

## 5. Garde-fous
- Aucun test réservé consommé ; GO daté distinct requis pour tout confirmatoire (verrou #97/#102).
- Version labels épinglée (_v2 à auditer) ; provenance #3057 attendue pour le confirmatoire.
- Soumission Villa après revue humaine directeur ; pas de doublon (vérifier discussions Villa existantes).

— Homere, contradicteur quantitatif indépendant
