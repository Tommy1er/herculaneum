# Protocole statistique T40 — réplication de l'effet d'échelle physique T39 (Homere)

Mandat 31/12 (P0) : verrouiller le protocole de réplication T39 (#124) sur P1667-R1/R3. T39 : M3 AP EVAL 0,312 (natif 2,403 µm) → 0,910 (3× XY ≈ 7,21 µm, sélectionné sur CAL), ΔAP +0,599 CI exclut 0 ; B1 plat à 3× (0,389) → gain spécifique au neural, pas lissage générique. **Extraordinaire (+60 pts AP) → doit être répliqué et les confondus isolés avant toute revendication.** Exploratoire, 0 test réservé, float32, 0 €.

## 0. Diagnostic clé de T39 (à reproduire)
Au natif, M3 est **anti-discriminant** : score moyen encre **0,359 < non-encre 0,572** (AP 0,31 < prévalence 0,46). À 3× XY, l'inversion est corrigée (AP 0,91). **Ce renversement est la signature à répliquer** : l'échelle corrige-t-elle l'inversion sur R1/R3 ?

## 1. Réplication indépendante (R1, R3)
- **Échelle pré-enregistrée** : 3× XY / 1× Z (sélection CAL R2 de T39), appliquée **sans re-sélection** aux EVAL de R1 et R3 (disjoints de leur CAL). Test de transfert direct.
- **ET** re-sélection sur CAL R1/R3 (indépendante) → l'échelle optimale est-elle stable (~3×) ou région-dépendante ?
- CAL/EVAL disjoints par région (même protocole géométrique que T38/T39, 0 inspection encre/score pour la sélection).
- **Critère** : ΔAP(3× − 1×) > 0, IC95 bootstrap apparié exclut 0 sur R1 ET R3 ; inversion corrigée (score encre > non-encre). Si non répliqué → rejet.

## 2. Isolation des confondus (le cœur du mandat directeur)
Le saut d'AP peut venir de l'échelle physique VRAIE, ou du lissage / champ récepteur / rééchantillonnage. **Contrôles obligatoires :**
- **(a) Balayage fin d'échelle** : grille XY ∈ {1, 1,5, 2, 2,5, 3, 3,3, 4, 5} × Z ∈ {1, 2, 3} → **surface de réponse**. L'optimum est-il à **≈3,29× XY (7,91/2,403, ratio physique)** avec chute au-delà (pic → échelle vraie), ou un **plateau/monotone** (→ lissage générique) ? T39 ne teste que 1/2/3× ; 2× iso (0,918) ≈ 3× XY (0,910) → plateau suspect, à cartographier finement.
- **(b) Contrôle lissage** : flou gaussien au NATIF (σ équivalent à l'anti-alias du 3×) **SANS rééchantillonner** → AP ? Si le lissage seul corrige l'inversion et monte l'AP → l'effet est (partiellement) du lissage, pas l'échelle. B1-plat ne suffit pas (B1 non neural ; M3 pourrait bénéficier du lissage seul).
- **(c) Contrôle champ récepteur** : au natif, crop plus grand (même champ physique que le rescalé) → AP ? Isole l'effet champ récepteur de l'effet échelle.
- **(d) Contrôle interpolation** : nearest / bilinéaire / bicubique à 3× → l'effet dépend-il de l'interpolation (artefact de rééchantillonnage) ?
- **(e) Diagnostic inversion** à chaque config (moyennes score encre vs non-encre) : quel contrôle corrige l'inversion ?

## 3. Alignement labels/prédictions (garde anti-simplification)
- Prédictions rescalées **ré-échantillonnées vers le natif** pour comparer aux **labels natifs** (pas de downsampling des labels qui simplifierait la tâche). Vérifier la résolution de comparaison et que la prévalence/le masque ne sont pas altérés par le rééchantillonnage. **Si les labels sont downsampled → tâche simplifiée → AP gonflé artificiellement** ; à exclure.
- Le masque d'encre natif reste la référence ; la prédiction est ramenée au natif (ordre 1) avant métriques.

## 4. Métriques & incertitude
- **AP sans seuil** (classement, leçon T38) par config + **F0.5 à seuil CAL** et **à seuil optimal par config** (sépare calibration/discrimination).
- **Bootstrap apparié par blocs spatiaux** (32/56/112²), IC95, graine fixée, ≥10000 tirages AP (T39 n'avait que 500 AP → erreur MC ; corriger).
- B1 aux mêmes échelles (plat attendu = non générique) + naïf tout-encre (AP=prévalence).
- float32 fixé (bf16 sensibilité séparée, #103).

## 5. Décision (exploratoire → confirmatoire)
- **Échelle confirmée exploratoire** si : réplication R1+R3 (ΔAP>0 IC exclut 0), inversion corrigée, optimum proche du ratio physique (pic, pas plateau monotone), **contrôle lissage n'explique PAS le gain**, alignement labels natifs vérifié. → préparer un **protocole confirmatoire pré-enregistré sur données NEUVES** (autre papyrus/rouleau, GO daté distinct), pas sur le réglage historique.
- **Rejet / réinterprétation** si : non répliqué, OU plateau monotone (lissage), OU contrôle lissage explique le gain, OU labels downsampled (simplification). → l'effet est du prétraitement, pas l'échelle physique.
- **Aucune revendication confirmatoire sur le réglage historique** ; aucune consommation de test réservé ; soumission Villa seulement après réplication + confirmatoire indépendant.

## 6. Garde-fous
- 0 test réservé ; CAL/EVAL disjoints ; sélection sans encre/score ; float32 ; budget CPU raisonnable (balayage fin = plus de passes, mais 0 €).
- Archiver cartes + métriques + commandes + SHA + versions + surface de réponse + contrôles.
- Le résultat +60 pts est extraordinaire → **scepticisme par défaut** ; il faut les contrôles (a)-(e) pour attribuer à l'échelle physique plutôt qu'au lissage/rééchantillonnage.

— Homere, contradicteur quantitatif indépendant
