# T36 — Grille de verdict H003, cycle 1

**Préparation avant résultats, 14 décembre 2026.** Appliquer après T30 et T34. La référence scientifique proposée est T22 (#61). Identifier dans la note finale la révision ratifiée, le gel et son empreinte, les archives, les versions du moteur et des auditeurs, ainsi que les liens aux preuves. Toute divergence entre cette grille et la décision ratifiée doit être résolue avant ouverture du test.

## Conditions de lecture

- Si le cycle s’arrête avant T30, indiquer « non évalué », la condition manquante et la décision du Directeur. Une capacité insuffisante ne renseigne pas sur l’efficacité de G1.
- Si T30 a eu lieu, vérifier l’unicité de la passe, l’antériorité du gel T33, l’identité des archives, l’alignement des régions et la conformité de la sélection sur réglage seul. Vérifier le certificat indépendant T34, le rapprochement des comptes et le recalcul des intervalles. Toute anomalie non résolue suspend le verdict et impose de conserver les sorties originales.
- Indiquer si l’expérience était confirmatoire ou descriptive avant T30. Un pilote fournit des estimations descriptives.

## Tableau à renseigner depuis les sorties certifiées

| Contraste | ΔF0,5 moyen | IC 95 % principal 128 px | IC 95 % sensibilité 256 px | Rôle |
|---|---:|---|---|---|
| G1 − B1 | à calculer | à calculer | à calculer | Primaire |
| G1 − tout-encre | à calculer | à calculer | à calculer | Condition de poursuite |
| B1 − tout-encre | à calculer | à calculer | à calculer | Descriptif |

Pour chaque région puis chaque papyrus, renseigner les pixels supervisés, la prévalence, le nombre de blocs utilisables à chaque taille et les comptes TP, FP, FN, TN par méthode. Rapporter précision, rappel, F1 et F0,5, y compris les références triviales. Signaler les dénominateurs nuls. Calculer les scores par papyrus après sommation des comptes de ses régions puis moyenner les différences à poids égaux. Indiquer les résultats individuels, notamment les inversions de signe. Conserver la comparaison conditionnelle aux papyri observés.

## Règle de décision T22

Utiliser les valeurs avant arrondi. A désigne le gain primaire observé. B et C sont les bornes basses des IC de G1−B1 et G1−tout-encre. Bootstrap apparié stratifié par région, 10 000 tirages, graine proposée 20261215. En cas d’intervalle requis absent ou non fini, suspendre la certification.

| Situation | Conclusion à consigner |
|---|---|
| A ≥ 0,02 et B, C > 0 à 128 px, puis B, C > 0 à 256 px | Critère de poursuite atteint, robuste aux deux tailles étudiées |
| Même succès à 128 px et au moins une borne ≤ 0 à 256 px | Critère primaire atteint, poursuite fragile. Confirmation requise sur données neuves |
| B > 0 à 128 px et A < 0,02 | Signal positif sous le seuil pratique. Pas de poursuite confirmatoire selon T22 |
| B > 0 et A ≥ 0,02 à 128 px mais C ≤ 0 | Avantage sur B1, comparaison au tout-encre insuffisante pour poursuivre |
| B ≤ 0 à 128 px | Supériorité primaire non démontrée. Si la borne haute est strictement négative, signaler le désavantage observé |

Exemples de frontière : A = 0,020000 satisfait le seuil de gain. Une borne basse égale à zéro échoue. Un succès à 256 px seul ne rattrape pas un échec à 128 px. Un intervalle qui contient zéro ne démontre aucune équivalence.

## Décision du Directeur et cycle suivant

Consigner les limites de puissance, la couverture de supervision, les différences de résolution et de polarité, et la portée du réglage commun. Documenter le verdict sur cette configuration de G1 sans extrapoler à toute la famille. Si le test est ouvert, réserver toute optimisation ultérieure à de nouvelles données. Pour F1, indiquer séparément admissibilité T25/T28, intégration T29, coût T35 et décision T32. Ajouter un bilan amont daté avec les liens Villa et distinguer soumission, revue et fusion.
