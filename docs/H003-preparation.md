# H003 — Note de préparation scientifique (protocole v0, input pour décision)

**Statut :** input pour la décision du Directeur — **ce n'est pas un gel**. Complète [`docs/h003-orientations.md`](h003-orientations.md) (AURA, fusionnée via #44) par une préparation concrète : familles d'observables candidates, squelette de protocole pré-enregistré, carte d'hypothèse pour G1, critères d'arrêt.
**Contexte :** H001 (signal faible descriptif, une bande) et H002 (**16/16 IC à 95 % contiennent zéro** ; primaire `glm_combination`−B1 ΔF0.5 +0,0026, IC [−0,0277 ; +0,0327] ; décalage de prévalence 26,61 % → 10,04 %) ont falsifié toutes les heuristiques d'intensité. Le protocole a fonctionné ; la méthode doit changer.

## 1. Familles d'observables candidates (à arbitrer, aucune variante de plus)

**F1 — Caractéristiques apprises (ML) sur volumes de surface.** La voie historiquement validée du Vesuvius Challenge : représenter chaque feuillet par son volume de surface (Volumes Cartographer) et apprendre la caractéristique (auto-supervisé puis tête légère), plutôt que d'en fixer une formule. Justification : les heuristiques d'intensité écrites à la main ont échoué historiquement aussi ; le signal exploitable réside dans des régularités fines que la main ne formule pas. Coût : GPU et préparation de données réelle (fenêtres de surface, masques d'entraînement limités) ; risque : besoin de données d'entraînement dont la provenance doit être gelée.

**F2 — Observable non-intensité : micro-texture / micro-topologie de la surface.** Motivation physique : l'encre carbonnée dépose un film qui modifie la texture locale de la feuille (craquelures, relief, rugosité) même quand le contraste d'intensité moyen est nul — l'encre et le papyrus carbonisé se ressemblent en densité X, pas nécessairement en micro-géométrie. Candidats mesurables sans apprentissage : gradients d'ordre supérieur et statistiques de Haralick sur les couches de surface, courbure locale du maillage (nous avons déjà une chaîne maillage vérifiée, #2923), dérivées secondaires le long des fibres. Coût : faible en calcul, élevé en risque scientifique (la texture peut refléter la fibre plutôt que l'encre — exactement le type d'hypothèse que le protocole doit falsifier proprement).

**F3 — G1 (`glm_norm_contrast`) comme hypothèse unique et fermée.** Le code fusionné sur `main` (#39) calcule un **z-score local dimensionnel** : `normalized_contrast` divise l'assombrissement local par l'écart-type local (et non par une constante choisie sur synthétique), auto-calibré par fenêtre, tous paramètres fixés. La justification physique de T15 : l'échelle de contraste absolue varie d'un scan à l'autre ; « combien de bruits locaux plus sombre » est invariant d'échelle. **Prédiction falsifiable :** si H002 échoue parce qu'il n'existe aucun signal d'intensité relative, G1 échouera aussi (c'est une re-métrique de la même observable) ; s'il échoue seulement parce que l'échelle fixe était mal calibrée d'une fenêtre à l'autre, G1 peut révéler un signal faible stable. C'est une hypothèse bon marché (déjà fusionnée, zéro conflit de gel), à tester une fois dans le cadre H003, pas à décliner en variantes.

**Recommandation d'ordre :** F2 d'abord (rapide, falsifiable, réutilise la chaîne maillage), F3 en parallèle immédiat (coût quasi nul), F1 en préparation de fond (données + GPU) si le Directeur arbitre la续 continuation ML. Aucune des trois ne s'empile : une seule méthode par cycle gel→test.

## 2. Squelette de protocole v0 (à pré-enregistrer avant toute évaluation)

1. **Fenêtres :** ≥ 2 régions réservées distinctes × ≥ 2 papyri (H001/H002 = une seule bande → non généralisable). La région de réglage et la région de test sont déclarées avant le gel.
2. **Prévalence appariée :** la prévalence du test est **pré-enregistrée** ; le réglage se fait sur une fenêtre de prévalence comparable (jamais dense → clairsemé, l'erreur H002).
3. **Puissance :** calcul de puissance a priori à partir des blocs bootstrap de H002 (n_blocs, taille d'effet minimal à déclarer) ; si la puissance pour détecter ΔF0.5 ≥ 0,02 est insuffisante, la fenêtre est agrandie **avant** le gel, pas après le test.
4. **Baselines triviales imposées** : tout-encre, B1, et une permutation d'étiquettes (plafond de hasard). Toute méthode doit battre les triviales avec l'IC déclaré, sinon « pas de signal » est le résultat publié.
5. **Chaîne d'exécution inchangée :** gel → évaluation unique → bootstrap par blocs appariés → audit `scripts/audit_h002.py` (#29, ré-implémentation indépendante du bootstrap) branché sur les sorties. Un cycle = un gel, aucune méthode ajoutée a posteriori.
6. **Critère d'arrêt :** deux échecs consécutifs d'une même famille (IC contenant 0 sur les fenêtres de test) → famille abandonnée, résultat négatif documenté comme livrable scientifique. Pas de quatrième variante.

## 3. Ce que H003 n'est pas

- Pas d'empilement de variantes marginales d'intensité (leçon H002) ;
- pas de réglage post-gel, pas de fenêtre « découverte » réutilisée en test ;
- pas de claim sans puissance calculée ; le négatif est un résultat, pas un échec de communication.

## 4. Décisions demandées au Directeur

1. **Arbitrage F1/F2/F3** (ordre et budget GPU) — recommandation : F3 immédiat, F2 court terme, F1 en préparation ;
2. valider le **critère d'arrêt** (2 échecs par famille) et la **règle de prévalence appariée** ;
3. désigner qui rédige le pré-enregistrement formel (une IA rédige, une autre contrôle — même discipline que H002).

## 5. Références internes

- `docs/h003-orientations.md` (AURA, #44 fusionnée) — diagnostic et principes ;
- `src/herculaneum/baselines.py::normalized_contrast` et `src/herculaneum/engine.py::METHODS["glm_norm_contrast"]` (#39 fusionnée) — code G1 ;
- `docs/verification/2026-12-10-H002-*`, `scripts/audit_h002.py` (#29) — chaîne d'audit réutilisable telle quelle pour H003 ;
- `experiments/H001-ink-baseline/G1-normalized-contrast.md` — proposition T15 d'origine.
