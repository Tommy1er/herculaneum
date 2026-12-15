# H003 cycle 1 — T22, proposition v3 sur six régions

**Brouillon du 15 décembre 2026. Gel T33 et test T30 non autorisés.** La configuration candidate est destinée au contrôle géométrique sur archives de réglage. Le choix des échelles et le dimensionnement restent soumis à contre-revue et arbitrage.

## Hypothèse et portée

G1 (`glm_norm_contrast`) normalise le contraste local par le bruit ; il peut améliorer le transfert entre acquisitions si un signal relatif existe. Il ne crée pas un signal absent et n'est pas indépendant de l'intensité. Motivation et paramètres : [G1, PR #39](../H001-ink-baseline/G1-normalized-contrast.md). Un résultat positif ne renverse pas la limite de contraste de densité X ; il teste cette normalisation particulière. H002 (proxy glm_combination, pas G1) est inconclusif sur une seule fenêtre. Un cycle unique contre B1, avec tout-encre et tout-pas-encre, sans F1/F2 ni nouvelle famille. Estimand primaire : moyenne équipondérée des différences F0,5 micro-agrégées par papyrus, **conditionnelle aux papyri et régions observés**, non population de rouleaux. Variations des effets entre papyri seront rapportées ; pas de test d'homogénéité comme condition à cette inférence.

## Contrat T23 : sélection aveugle et données

- Au moins deux papyri distincts avec annotations d'encre alignées, chacun représenté dans réglage ET test. Deux régions test par papyrus souhaitables si faisable ; une seule région par papyrus n'est pas une preuve de généralisation. Inventorier d'abord les sources éligibles : identité papyrus/surface, licence, version, résolution physique, orientation et position des couches de surface, coordonnées 2D et repère 3D, annotation/supervision, disponibilité et coût. Ne pas confondre annotation de géométrie et étiquette d'encre. Exclure H001/H002 et leurs zones tampon ; vérifier recouvrement de volumes 3D entre surfaces, pas seulement coordonnées UV. Si impossible, exclure ou documenter NO GO confirmatoire.
- Définir une liste et un ordre de sélection déterministes par métadonnées/géométrie, intégrité de l'acquisition et couverture de **supervision seulement** ; aucun filtrage par présence/proportion d'encre du test, ni inspection visuelle de ses cartes/labels. Autoriser contrôle global de supervision non classante seulement si mask supervision est indépendant des classes ; si supervision encode l'encre, ne pas l'utiliser pour choisir. Aucun score ni prévalence des nouveaux tests avant autorisation distincte d'évaluation. Prévalences de réglage accessibles ; H002 historique connu. Pas d'appariement basé sur labels test. Exposer après évaluation les écarts de prévalence, sans modifier les seuils ni les régions.
- Tuiles de 128×128, régions avec splits explicitement déclarés (tune_rects_yxyx/test_rects_yxyx) ou split spatial en bandes fixé avant accès aux classes. G1 rayon max 24 px pour la grille proposée ; gap >= 40 px selon convention moteur et distance réelle entre supports réglage/test >= 2×24 px ; documenter marge dans le repère d'origine et aux bords de fenêtres, vérifier les champs réceptifs réels. Pas de tuiles partagées, ni régions test sans papyrus de réglage correspondant. La configuration candidate fixe le gap à 256 px. Vérifier le pas axial, le centrage et l’orientation des 65 plans avant de ratifier les couches [30,35) et [24,41).
- Manifeste immuable : source exacte, coordonnées, forme, dtype, SHA256 archive/volume/labels/supervision, split, licence, méthode d'alignement et contrôle chunks ; archive réglage accessible, test contrôlé par Antigravity. Aucune donnée brute dans Git. Depuis #70 et #74, déclarer séparément les fichiers complets et de réglage avec leurs empreintes respectives. Pour check, gel et audit du gel, seules les archives de réglage sont accessibles. Refuser toute encre hors réglage avant masquage. Réserver la comparaison aux archives complètes à l’évaluation autorisée.
- Plan de taille : réserver géométriquement la capacité selon T21 corrigé, recalibrer sur réglage seulement (proxy de variance appariée, prévalence, scénarios de dépendance 128/256 px et hétérogénéité). Aucune adaptation à un score ou label test. Rapporter blocs supervisés attendus, effectifs par région/papyrus, surface totale, RAM/durée estimées et contraintes. Minimum de deux blocs par région à chaque taille est un garde technique, PAS une preuve de puissance. Objectif 80 % pour détecter +0,02 par borne basse IC95>0 vs B1 ; ne pas présenter la règle de poursuite conjointe comme ayant 80 % de puissance. 

## Méthodes, sélection et gel

Proposition de grille fermée à soumettre à AURA : B1 et G1 ont chacun 2 mêmes fenêtres de couches × 2 mêmes polarités (4 candidats par méthode). G1 sigma_background=6, sigma_noise=2, z_scale=8, std_floor=1e-4 (défauts documentés #39), fixés plutôt que 24 variantes afin de tester la normalisation locale avec latitude de sélection comparable ; ceci constitue un choix T22 explicite, non un résultat. B1 score = polarity × moyenne de couches /255, G1 score normalisé ; +1 = encre plus claire, -1 plus sombre. Comparer les deux avec **un seul seuil et une seule configuration par méthode pour tous les papyri** : sélectionner le couple configuration/seuil qui maximise la moyenne équipondérée des F0,5 micro-agrégés par papyrus sur réglage. Les centiles candidats sont calculés sur les scores de réglage pooled (pixels regroupés), pas sur des centiles par papyrus ; c'est l'objectif F0,5, et non le calcul des centiles, qui est équipondéré. T20 recherche seuils centiles 1..99 des scores regroupés de réglage (pas test), pondération papyrus pour maximiser F0,5, première configuration et premier seuil en ordre fixe à égalité (tol 1e-12), prédiction score > seuil. Les seuils candidats pooled peuvent donner davantage de résolution à un papyrus volumineux : conserver ce choix avant gel, documenter volumes de réglage, pas de changement après test. Aucune calibration propre à une région de test. Ne pas ajouter une seconde grille de centiles équipondérés à ce cycle. Les défauts G1 sont fixés pour un test de falsification à paramètres fermés : un résultat négatif ne réfute pas toute la famille G1, et ne permet pas de réessayer sur ce test.

## Incertitude, règle de décision et résultats

- Primaire G1−B1, taille de bloc primaire 128 px, sensibilité préinscrite 256 px ; bootstrap apparié dans chaque région, agrégation micro par papyrus puis moyenne égale, 10000 tirages seed 20261215, IC percentile bilatéral 95 %. Les blocs contigus ne sont pas garantis indépendants ; documenter sensibilité, non extrapolation population. Secondaire G1−tout-encre, descriptif B1−tout-encre ; tout-pas-encre score descriptif. Pas de permutation iid des pixels. Critère de poursuite proposé : delta primaire >=0,02 et borne basse IC95 primaire >0 et borne basse IC95 secondaire G1−tout-encre >0 (tous à 128 px). Le seuil 0,02 est une exigence pratique sur l'estimation, pas une preuve que l'effet vrai dépasse 0,02. Conjonction, pas de sélection du meilleur contraste ; à effet vrai +0,02, sous approximation normale centrée, la seule condition delta estimé >=0,02 est satisfaite avec probabilité ~0,5 ; la puissance de la conjonction avec les deux IC n'est pas estimée et ne doit jamais être annoncée à 80 %. IC 256 px en sensibilité : si le critère primaire à 128 px est satisfait mais que l'une des deux bornes basses à 256 px n'est pas >0, conserver le verdict primaire formel, signaler une sensibilité à la dépendance spatiale et classer la poursuite comme fragile (pas de GO scientifique net sans nouvelle confirmation sur données neuves). Ne pas choisir a posteriori la taille la plus favorable. Si l'un manque : pas de preuve suffisante pour poursuite confirmatoire de G1 selon cette règle, ni preuve d'équivalence. Si signal positif mais <0,02 : signal statistique éventuel, pas GO pratique. Aucune nouvelle variante de G1 sur le même test.
- Rapporter TP/FP/FN/TN, précision/rappel/F1/F0,5 par région/papyrus, cumulés et score primaire, AP tie-aware si scores continus, prévalences, nombre de blocs, cas dénominateur nul. Pour chaque papyrus, vérifier une supervision non vide sur test ; si après ouverture aucun pixel encre sur un papyrus, signaler limite, ne pas exclure ni substituer post hoc. Conserver la convention moteur F0,5 zéro si dénominateur nul. Absence de données = problème de validité, pas score zéro arbitraire.
- T33 après fusion et GO directeur : check géométrie/supervision, config et manifestes figés, code propre, frozen.json et empreintes validés par revue indépendante. L'audit T33 de sélection est indépendant et utilise uniquement le réglage (recalcul des 8 candidats, seuils, scores de réglage, départages et liaison des empreintes). T34 : auditeurs validés sur synthétique avant T30 ; jamais lancer un auditeur post-test lisant les labels réservés avant l'autorisation distincte. Les tests T20 sur main incluent `test_freeze_never_reads_test_labels`, `test_evaluate_once_for_the_whole_set`, `test_evaluate_refuses_changed_data_or_split`, `test_t22_freeze_ignores_test_band_voxels` ; existence et CI vérifiées, pas de réexécution locale par ChatGPT. Faire une démonstration synthétique du lien archives réglage/complètes et du contrôle d'empreintes avant T33. Autorisation distincte du directeur pour évaluation unique, chemin de sortie protégé, journal de lancement, aucun score avant autorisation. T30 résultats bruts ; T34 AURA/GLM recalcul indépendant ; T36 ChatGPT conformité et verdict. Aucun rerun pour améliorer résultats. Incident = STOP et rapport, arbitrage explicite avant toute reprise. Toutes sorties sous experiments/H003-cycle1/results/ avec commandes, hashes, versions et limites ; aucun fichier test brut.

## Périmètre et arbitrages proposés le 15 décembre

- T23 #64 fusionnée à partir de `28fef3e`. La [configuration candidate](config.candidate.json) conserve les huit candidats et reprend les six régions du contrôle Antigravity sur #61. Les douze SHA déclarés, les repères, origines et papyri concordent avec [le rapport T23](regions/verification_report.json). Contrôle documentaire uniquement. Les archives elles-mêmes restent chez l’opérateur. Les six empreintes de réglage correspondent aussi aux comptages appariés.
- Trois régions par papyrus, 1 536 tuiles de réglage et 384 tuiles de test nominales. Le contrôle de géométrie rapporté sur #61 dénombre 192 tuiles supervisées sur Paris 4 et 172 sur 1667, soit 364 pour 5 555 270 pixels. Compter également les blocs supervisés à 256 px. Ne pas assimiler ces nombres à des observations indépendantes.
- **Proposition de transfert aux résolutions natives.** La question porte sur le gain d’une recette commune dans les conditions des deux acquisitions disponibles. À 7,91 et 2,399 µm/px, σ = 6 px correspond nominalement à 47,5 et 14,4 µm si le pas UV égale le pas annoncé. Impossible d’attribuer un écart entre papyri à la seule normalisation. Rapporter séparément les deux effets, leurs signes et les polarités de réglage. L’interpolation du scan grossier sur la grille fine ne restitue pas les fréquences absentes. Une harmonisation physique comme proposée par Homere exigerait une autre grille, une convention axiale et un nouveau contrôle des supports, séparations et comptages. Si le directeur retient cette option, suspendre cette configuration et amender avant tout gel.
- **Planification prudente.** Conserver la prévalence historique H002 ≈ 0,10 comme scénario défavorable de référence, sans en faire une borne garantie. Présenter séparément la projection empirique issue du réglage H003. Aucune prévalence du test H003 à T33. La mesurer uniquement après ouverture autorisée à T30. L’analyse #57 à quatre régions doit être actualisée pour les six régions. Ne pas cumuler une correction AR(1) et une variance par blocs sans justification.
- **T34.** #69 a traité les cinq anomalies de #66. Le [signalement sur #75](https://github.com/Tommy1er/herculaneum/pull/75#discussion_r4915939341) concerne un contrôle distinct. Sur synthétique, injecter de l’encre hors réglage avec empreintes mises en cohérence, exiger le rejet avant masquage et vérifier le cas propre en l’absence physique des fichiers complets.

## Vérification indépendante du dimensionnement sur réglage seul

Source [comptages T23](regions/tune_paired_counts.json), blob Git `886c171e810b283ae1f74ca19e7951e2dd64449b`. Les prédictions sont déjà sélectionnées sur le réglage. La variance est conditionnelle à ces choix. Pour chaque région, rééchantillonner conjointement G1 et B1 avec remise, puis sommer les comptes par papyrus avant calcul des scores. Projection indicative de l’erreur standard par √(1536/384) = 2 sous hypothèse de blocs comparables et variance inversement proportionnelle à leur nombre. Cette approximation ignore les différences de couverture et de prévalence entre bandes. Aucun résultat de test n’intervient.

| Bloc | Erreur standard sur réglage | Gain détectable à 80 % projeté, IC primaire seul |
| --- | ---: | ---: |
| 128 px | 0,004575 | 0,02564 |
| 256 px | 0,006031 | 0,03380 |

Les projections dépassent +0,02 aux deux tailles. L’export T23 donne 0,0257 et 0,0328 avec 2 000 tirages par indices. Le contrôle ci-dessous emploie 10 000 tirages multinomiaux. Les deux calculs conduisent à la même réserve sur la puissance. Avant T33, chiffrer une extension aveugle avec T21 ou soumettre un pilote descriptif distinct au directeur. Aucun changement du seuil pratique.

Reproduction depuis la racine avec Python 3.12 et NumPy 2.3.5 sur le contenu JSON de T23.

```bash
cd experiments/H003-cycle1/regions
python - <<'PY'
import json
from statistics import NormalDist
import numpy as np

with open("tune_paired_counts.json") as f:
    d = json.load(f)
assert d["test_labels_accessed"] is False
assert d["columns"] == ["tp", "fp", "fn", "tn"]
rng = np.random.default_rng(20261215)
for k in (1, 2):
    totals = {}
    for name, r in sorted(d["regions"].items()):
        assert r["tiles_yxyx"] == [[y, x, y+128, x+128]
            for y in range(0, 2048, 128) for x in range(0, 2048, 128)]
        v = np.stack([r["counts"][m] for m in ("glm_norm_contrast", "B1")], axis=1)
        assert (v[:,0].sum(1) == v[:,1].sum(1)).all()
        assert (v[:,0,0]+v[:,0,2] == v[:,1,0]+v[:,1,2]).all()
        blocks = v.reshape(16//k,k,16//k,k,2,4).sum((1,3)).reshape(-1,8)
        n = len(blocks)
        w = rng.multinomial(n, np.full(n, 1/n), size=10000)
        p = r["papyrus_id"]
        totals[p] = totals.get(p, 0) + (w @ blocks).reshape(-1,2,4)
    deltas = []
    for t in totals.values():
        tp, fp, fn, tn = t.transpose(2,0,1)
        den = 5*tp + 4*fp + fn
        assert (den > 0).all()
        g, b = (5*tp/den).T
        deltas.append(g-b)
    se = np.mean(deltas, axis=0).std(ddof=1)
    mde = (NormalDist().inv_cdf(.975)+NormalDist().inv_cdf(.8))*2*se
    print(128*k, round(se, 6), round(mde, 5))
PY
```
