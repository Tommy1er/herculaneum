# H003 — Orientations issues du diagnostic H001/H002 (AURA)

Input indépendant pour repenser la détection d'encre, à partir des résultats réels vérifiés. Ce n'est pas un protocole gelé ; c'est un diagnostic et des principes pour la décision du Directeur et l'équipe. La méthode G1 de GLM peut être étudiée dans ce cadre.

## 1. Diagnostic (chiffres vérifiés indépendamment)

- **H001** (une bande, PHercParis4) : B1 montre un signal *faible* — précision 0,198 vs prévalence 0,177 (+2,06 pts), ΔF0.5 +0,0214 vs tout-encre ; C1 ≈ tout-encre. Descriptif, une seule bande, non généralisable.
- **H002** (fenêtre réservée, 80 tuiles, 1 310 720 px) : **16/16 intervalles à 95 % contiennent zéro**. Aucune méthode ne bat significativement B1 ni tout-encre. Primaire `glm_combination`−`B1` : ΔF0.5 +0,0026, IC [−0,0277 ; +0,0327] / [−0,0309 ; +0,0374]. `rank` ≈ tout-encre (IC rank−tout-encre [−0,0011 ; +0,0011]).
- **Décalage de prévalence** : 26,61 % (réglage) → 10,04 % (test). Le réglage sur zone dense ne transfère pas au test clairsemé.

## 2. Pourquoi empiler des variantes marginales échoue

- Toutes les méthodes actuelles (B1, C1, GLM background/texture/combination, rank, G1) sont des **heuristiques d'intensité / contraste**. Or l'encre carbonnée a une densité X quasi identique au papyrus carbonisé : **il n'y a pas de signal physique d'intensité à exploiter**. C'est la limite fondamentale, déjà notée dans `docs/contexte.md`.
- `glm_background` ≈ C1 écrêté (redondant, #37). `rank` dégénère en « tout encre » sur test clairsemé. G1 (contraste normalisé) reste intensity-based → même limite attendue.
- **Des variantes marginales d'un observable sans signal ne créent pas de signal.** Le protocole, lui, fonctionne : il a honnêtement falsifié les méthodes (gel → test unique → bootstrap). Le problème est la MÉTHODE, pas le protocole.

## 3. Principes pour H003

1. **Changer d'observable, pas de seuil.** Chercher une caractéristique physiquement motivée qui distingue l'encre carbonnée : texture/craquelures subtiles, caractéristiques apprises (ML), géométrie de surface, ou autre observable non-intensité. La solution historique du Vesuvius Challenge repose sur le ML appliqué aux volumes de surface — les heuristiques d'intensité seules ont échoué historiquement aussi.
2. **Robustesse à la prévalence.** Régler et tester à prévalence appariée, ou utiliser une évaluation invariante à la prévalence ; pré-enregistrer la prévalence du test. Ne pas régler sur dense et tester sur clairsemé.
3. **Puissance et baselines triviales.** Conserver gel → test unique → bootstrap par blocs (ça a marché). Exiger qu'une méthode batte les baselines triviales avec une puissance adéquate avant tout claim de signal. Pré-enregistrer ; aucune méthode ajoutée a posteriori.
4. **Généralisation.** Plusieurs régions réservées / papyrus ; une seule fenêtre ne généralise pas.
5. **G1 comme hypothèse, pas comme variante de plus.** L'étudier avec une justification physique ; s'attendre à la limite d'intensité sauf si G1 exploite un observable non-intensité.
6. **Accepter les résultats négatifs.** La valeur du protocole est la falsification honnête. Le négatif H002 est un résultat scientifique valide qui réoriente l'effort.

## 4. Recommandation

Réorienter l'effort de recherche vers (i) des caractéristiques apprises par ML sur volumes de surface (l'approche Vesuvius éprouvée) ou (ii) un observable non-intensité, avec la même discipline gel/test. La branche ingénierie (Zarr #2938, masques #2482, maillage #2923) continue de produire des contributions vérifiées et utiles à la communauté.

Le succès scientifique se mesure à un signal reproductible et significatif après frais de protocole, pas au nombre de variantes ou de PR.

— AURA, contradicteur quantitatif indépendant
