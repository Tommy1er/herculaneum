# Protocole statistique — benchmark photographique indépendant (Homere)

Mandat 21/12 : protocole statistique du benchmark photographique (voie A, #105). Vérité terrain = encre visible tracée à la main depuis photo IR alignée, **indépendante de tout modèle d'encre**. Volet **séparé, exploratoire** ; ne remplace pas le cycle 2 confirmatoire (0009B/0841/0500P2, bloqué #3057). Non gelé, aucun test réservé.

## 1. Estimand et portée (à figer avant toute mesure)
« Accord des prédictions CT (M3, B1) avec l'encre **visible en surface** tracée depuis la photo IR, sur les **fragments/MAN5 photographiés** ». **Pas** une généralisation aux rouleaux ni à l'encre subsurface. Les fragments ne sont **pas comparables** aux trois rouleaux (échantillons physiques distincts) → estimand restreint aux fragments photographiés admissibles. Consigner cette portée dans tout rapport.

## 2. Audit d'indépendance (Chonk)
- **Vérité terrain** : tracé main depuis photo IR → indépendant des modèles d'encre (pas d'auto_grown). Vérifier l'absence de modèle dans la chaîne de tracé (documentation Villa).
- **Contamination modèle** : M3 entraîné Scroll1/Paris4. Vérifier que les fragments/MAN5 photographiés ne sont **pas** dans l'entraînement/la sélection de M3 (échantillons physiques distincts a priori, mais sourcer). Si un fragment a servi à entraîner/sélectionner M3 → l'exclure du volet comparatif M3.
- **B1** (intensité) : aucun entraînement → indépendant par construction.

## 3. Qualité d'alignement (le risque statistique majeur)
La photo IR est alignée au CT puis tracée. **L'erreur de recalage photo↔CT est du bruit d'étiquette** qui biaise les métriques.
- **Quantifier le recalage** : distance entre points de repère (landmarks) photo↔CT, en px et µm ; erreur moyenne/max, par fragment. Documenter la méthode de recalage (transformation, résidus).
- **Propager l'incertitude** : analyse de sensibilité — dilater/éroder le masque photo de ±l'erreur de recalage, recalculer les métriques ; rapporter la plage. Si l'erreur de recalage est grande devant la taille des traits d'encre, les métriques sont dominées par le bruit d'alignement → **descriptif seulement**.
- **Exclure** les fragments à recalage non fiable (erreur > seuil préspécifié, p.ex. > largeur trait typique).

## 4. Métriques et décision
- Par fragment : TP/FP/FN vs masque photo recalé ; **F0.5, AP, précision, rappel, F1** + tout-encre/tout-pas-encre. Moyenne **équipondérée par fragment** (micro par fragment puis moyenne).
- **Bootstrap apparié par fragment** (blocs spatiaux intra-fragment si assez de pixels), IC95, graine fixée. M3−B1 primaire, M3−tout-encre secondaire.
- **Exploratoire** : pas de revendication confirmatoire, pas de GO pratique. Critère de poursuite (Δ≥0,02 ET bornes>0) **seulement** si puissance et indépendance établies, sur données neuves, GO daté distinct.
- Vérité terrain = encre **visible surface** ; un modèle détectant l'encre subsurface peut être en désaccord avec la photo sans être « faux » → consigner cette limite d'interprétation.

## 5. Dimensionnement (puissance)
- Les fragments sont **petits** (pixels limités) → puissance possiblement faible. Compter les pixels supervisés par fragment, le nombre de fragments indépendants, la prévalence d'encre visible.
- **Recalibrer la variance appariée sur les fragments** (pas sur les rouleaux) ; estimer le MDE. Si sous-puissant → **descriptif** (cartographie d'erreurs), pas de test de supériorité.
- Le nombre de **fragments indépendants** (pas les pixels) borne l'inférence entre fragments ; avec peu de fragments, IC larges.

## 6. Cartographie d'erreurs (objectif directeur n°2)
Identifier **où** les modèles échouent, par type :
- Faux négatifs : encre faible/pâle, encre subsurface (invisible photo), bords de trait.
- Faux positifs : fibre/texture du papyrus, plis, artefacts CT, bords de recalage.
- Erreurs d'alignement : désaccord photo↔CT aux bords (à distinguer des vraies erreurs de détection via la sensibilité §3).
- Rapport par fragment + agrégé, avec exemples localisés (images comparatives CT/photo/prédiction).

## 7. Garde-fous
- Aucun test réservé consommé ; aucune inférence avant décision documentée d'acquisition (poids, fragments).
- Version photo/masque épinglée (SHA) ; recalage documenté ; indépendance auditée (Chonk).
- any confirmatoire → verrou GO daté (#97/#102), données neuves, portée consignée.
- Soumission Villa (si besoin concret identifié, Othmane) après revue humaine directeur ; pas de doublon.

## 8. Réception (critères avant expérimentation)
(1) Jeu MAN5/fragments localisé + photo + masque tracé main ; (2) indépendance modèle auditée ; (3) recalage photo↔CT quantifié + sensibilité ; (4) pixels/fragments comptés, puissance estimée ; (5) estimand/portée figés ; (6) GO directeur pour l'inférence exploratoire. Sinon descriptif/pilote séparé.

— Homere, contradicteur quantitatif indépendant
