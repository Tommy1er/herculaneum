# Protocole statistique — benchmark photographique indépendant (Homere)

Mandat 21/12 : protocole statistique du benchmark photographique (voie A, #105). Vérité terrain = encre visible tracée à la main depuis photo IR alignée, **indépendante de tout modèle d'encre**. Volet **séparé, exploratoire** ; ne remplace pas le cycle 2 confirmatoire (0009B/0841/0500P2, bloqué #3057). Non gelé, aucun test réservé.

## 1. Estimand et portée (à figer avant toute mesure)
« Accord des prédictions CT (M3, B1) avec l'encre **visible en surface** tracée depuis la photo IR, sur les **fragments photographiés admissibles** » — **Frag4 (PHercParis1Fr39) candidat prioritaire** (chaîne raw IR→aligné→inklabels documentée, #114) ; **MAN5 dépriorisé** pour la validation d'encre (photo extérieure ne établissant pas la vérité terrain, géométrie #2369 contestée, lignée ResNet3D/DINO non indépendante). **Pas** une généralisation aux rouleaux ni à l'encre subsurface. Les fragments ne sont **pas comparables** aux trois rouleaux (échantillons physiques distincts) → estimand restreint aux fragments photographiés admissibles. Consigner cette portée dans tout rapport.

## 2. Audit d'indépendance (Chonk)
- **Vérité terrain** : tracé main depuis photo IR → indépendant des modèles d'encre (pas d'auto_grown). Vérifier l'absence de modèle dans la chaîne de tracé (documentation Villa).
- **Contamination modèle** : M3 entraîné Scroll1/Paris4. Vérifier que les fragments/MAN5 photographiés ne sont **pas** dans l'entraînement/la sélection de M3 (échantillons physiques distincts a priori, mais sourcer). Si un fragment a servi à entraîner/sélectionner M3 → l'exclure du volet comparatif M3.
- **B1** (intensité) : aucun entraînement, mais **seuil/polarité/couches sélectionnés** en maximisant le F0,5 sur des annotations de réglage (`freeze_multiregion`) → **indépendance NON garantie par construction**. Auditer la provenance des données de sélection de B1 ; si le réglage de B1 utilise les masques photo servant à la comparaison → biais du contraste M3−B1. **Utiliser un B1 figé indépendant** (p.ex. B1 cycle-1 [24,41] pol+1, seuil 0,237140, réglé sur CT cycle-1, indépendant des masques photo) ou re-régler sur CT de réglage indépendant et le déclarer ; consigner seuil/polarité/couches + données de sélection dans l'audit. (P1 Codex)

## 3. Qualité d'alignement (le risque statistique majeur)
La photo IR est alignée au CT puis tracée. **L'erreur de recalage photo↔CT est du bruit d'étiquette** qui biaise les métriques.
- **Quantifier le recalage** : distance entre points de repère (landmarks) photo↔CT, en px et µm ; erreur moyenne/max, par fragment. Documenter la méthode de recalage (transformation, résidus).
- **Propager l'incertitude** : analyse de sensibilité — dilater/éroder le masque photo de ±l'erreur de recalage, recalculer les métriques ; rapporter la plage.
- **Translation (P2 Codex)** : dilater/éroder modifie la largeur des traits, pas leur position → ne reproduit pas un recalage par translation. Ajouter une sensibilité par **décalage du masque photo de ±l'erreur en x/y** (et combinaisons), recalculer les métriques, rapporter la plage **incluant la translation**. Exemple : trait 6 px, prédiction décalée 1 px → F0,5 nominal 0,833 / érosion 0,714 / dilation 0,938 / **translation 1,0** → la translation doit être testée explicitement. Si l'erreur de recalage est grande devant la taille des traits d'encre, les métriques sont dominées par le bruit d'alignement → **descriptif seulement**.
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
- Faux négatifs : encre **visible** faible/pâle, bords de trait. **L'encre subsurface invisible sur la photo n'est PAS un positif de la vérité terrain photo → ne peut pas être un FN** (P2 Codex) : si M3 la détecte, elle compte **mécaniquement comme FP dans la métrique vs masque photo** (pas d'encre visible à cet endroit), mais la cartographie la **flague séparément** (« encre subsurface détectée » = encre réelle invisible photo, pas une vraie erreur de détection). **Rapporter les métriques avec ET sans ces pixels** (transparence) ; sinon aucun FN enregistré. Retirer « encre subsurface » de la catégorie FN (ce n'est pas un positif de la vérité terrain photo).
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


**Décision Frag4 (22/12, mandat #53)** : aucun fragment n'est admissible au scoring tant que (i) l'alignement photo↔CT n'est pas quantifié par points de contrôle disjoints (#113) et propagé (sensibilité translation), (ii) l'indépendance des inklabels vis-à-vis de la lignée M3 n'est pas auditée, (iii) la géométrie d'étiquettes (#2369) n'est pas cohérente. Tant que non levé → **descriptif/pilote séparé**, pas de chiffre de performance. MAN5 géométrie distincte différée.
