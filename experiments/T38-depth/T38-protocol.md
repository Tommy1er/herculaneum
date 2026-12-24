# Protocole statistique T38 — sensibilité à la profondeur (Homere)

Mandat 22/12 : protocole statistique T38. **But : distinguer 3 phénomènes** que le F0.5 à seuil fixe confond (cf #112 : M3 AP=0,69 sur CAL mais seuil figé inadapté EVAL → rappel 0,0068). Exploratoire, GO donné, 5 configs 26 couches, mêmes poids/pixels/prétraitement, **seule la profondeur change**, budget 30 min CPU, 0 €, **0 test réservé**, float32 fixé (bf16 séparé, #103/#106).

## 1. Les 3 phénomènes à séparer
1. **Sensibilité à la profondeur** : la qualité de **classement** du modèle dépend-elle de la fenêtre de couches ? Mesurée par l'**AP sans seuil** par profondeur.
2. **Dérive du seuil de classification** : l'échelle de probabilité se décale-t-elle avec la profondeur, faisant échouer un seuil fixe ? Mesurée par l'**écart F0.5(seuil fixe) vs F0.5(seuil optimal par profondeur)** + le déplacement du seuil optimal.
3. **Vraie capacité de discrimination** : le meilleur AP atteignable à la bonne profondeur (capacité intrinsèque, indépendamment du seuil).

**Le F0.5 à seuil fixe seul ne distingue pas ces 3 effets** (leçon #112). Il faut l'AP (sans seuil) + le F0.5 à seuil optimal par profondeur.

## 2. Design
- **5 fenêtres de 26 couches** décalées (offsets arrêtés par le directeur), mêmes pixels EVAL, mêmes poids M3, float32, même prétraitement Villa exact (#96), même support (marge ≥ patch pour 0 bord Hann).
- **EVAL disjoint de tout réglage** (pas de sélection sur EVAL). Un **CAL séparé** (disjoint d'EVAL) pour choisir le seuil optimal par profondeur.
- Pour chaque profondeur d :
  - **AP_d** (sans seuil, sur EVAL) → discrimination.
  - **seuil_opt_d** = centile maximisant F0.5 sur CAL_d ; **F0.5_opt_d** sur EVAL à ce seuil.
  - **F0.5_fixe_d** sur EVAL au seuil de référence figé (cycle-1 ou nominal).
  - prob moyenne d'encre EVAL_d (calibration), rappel/précision.
- B1 (figé indépendant, #110 §2) et tout-encre/tout-pas-encre aux mêmes profondeurs (références).

## 3. Décomposition (lecture des résultats)
- **AP_d varie fortement avec d** (AP_best ≫ AP_nominal) → **sensibilité à la profondeur** : la fenêtre nominale [19:45) est mauvaise, une meilleure profondeur existe (lien dérive axiale #112 : M3 tire z29–34, rate z45).
- **AP_d stable mais F0.5_fixe_d ≪ F0.5_opt_d** → **dérive de seuil/calibration** : le classement est bon mais l'échelle prob décale avec la profondeur (le défaut #112).
- **AP_best** = **vraie capacité de discrimination** à la bonne profondeur. Si AP_best ≈ AP B1 → M3 ne discrimine pas mieux (pas de gain) ; si AP_best ≫ AP B1 → M3 a une capacité réelle mais mal exploitée (profondeur/seuil).
- Rapporter le **triplet (AP_d, F0.5_opt_d, F0.5_fixe_d)** par profondeur + le seuil_opt_d (sa dérive).

## 4. Incertitude
- **Bootstrap apparié par blocs spatiaux** intra-EVAL (graine fixée), IC95 sur AP_d, F0.5_opt_d, et les différences (AP_best − AP_nominal, AP_best − AP_B1, F0.5_opt − F0.5_fixe).
- Comparaisons appariées (mêmes pixels EVAL pour les 5 profondeurs) → puissance accrue.
- **Exploratoire** : pas de confirmatoire, pas de GO pratique ; si AP_best ≫ nominal et encourageant → développer une méthode adaptative (cycle suivant, données neuves, GO daté). Sinon abandon rapide de la piste.

## 5. Garde-fous
- 0 test réservé ; EVAL/CAL disjoints ; aucune sélection sur EVAL ; float32 fixé (bf16 en sensibilité séparée, ne pas confondre effet profondeur et précision).
- Même support pour les 5 profondeurs (sinon le support change et confond) ; marge ≥ patch (0 Hann bord).
- Prévalence EVAL consignée ; si CAL/EVAL prévalences différentes, le seuil_opt transfère mal → consigner (compound #112).
- Budget 30 min CPU ; 5 configs ; archiver cartes + métriques + commandes + SHA + versions.

## 6. Critère de décision (exploratoire)
- **Encourageant** : AP_best − AP_nominal > 0 avec IC95 excluant 0 (la profondeur améliore le classement) ET AP_best competitive vs B1 → piste adaptative à instruire.
- **Négatif** : AP_best ≈ AP_nominal ≈ AP B1 (IC incluent 0) → la profondeur n'explique pas la contre-performance ; abandon rapide.
- **Dérive de seuil dominante** : AP stable, F0.5_fixe ≪ F0.5_opt → le problème est la calibration, pas la profondeur ni la discrimination → recalibration par profondeur/localisation (pas une méthode adaptative de profondeur).

— Homere, contradicteur quantitatif indépendant
