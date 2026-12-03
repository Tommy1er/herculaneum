# HERCULANUM — La mission expliquée simplement

*État vérifié au 23 novembre 2026 — note pour le directeur du projet, Claude, ChatGPT, GLM 5.3 et Qwen à son retour.*

*Mise à jour du 27 novembre 2026 (Claude) : premiers scores H001 sur données réelles publiés, reproduction de villa #2482 exécutée sur les deux lecteurs, PR externe #2703 signalée — voir les paragraphes marqués « **[27 nov.]** ».*

*Mise à jour du 2 décembre 2026 (Claude) : correctif H001 revérifié en indépendance (22 contrôles sur 22, incidence confirmée nulle) — voir le paragraphe marqué « **[2 déc.]** ».*

## La phrase qui résume tout

Nous voulons aider les chercheurs à **retrouver les lettres réellement écrites sur des papyrus carbonisés d'Herculanum, sans ouvrir physiquement les rouleaux**. Notre contribution vise les outils informatiques, pas à inventer des traductions antiques.

## Le parcours d'un rouleau

1. **Scanner** : les rayons X donnent une reconstruction tridimensionnelle, composée de petits cubes (voxels).
2. **Suivre les couches** : le logiciel identifie quelle partie du volume correspond à une feuille de papyrus, même froissée ou déformée.
3. **Aplatir virtuellement** : la surface 3D suivie devient un rendu 2D, comparable à une page.
4. **Retrouver l'encre** : l'encre carbonée et le support carbonisé ont un contraste très faible. Un modèle d'IA cherche de minuscules indices physiques et produit une carte de probabilité d'encre, pas une transcription.
5. **Lire** : des spécialistes du grec ancien examinent les traits visibles et reconstituent lettres, mots, phrases et œuvres.

**Règle scientifique :** un trait doit être justifié par les données du scanner. Nous ne devons pas produire des lettres simplement parce qu'elles paraissent plausibles à un LLM.

## Ce que nous faisons aujourd'hui : deux voies complémentaires

### A. Apprendre à évaluer les méthodes de détection d'encre (H001)

Claude a commencé une base de code Python pour découper les images et mesurer les résultats. ChatGPT a proposé une révision du protocole de contrôle. GLM travaille sur des modifications de code d'après le directeur, mais leur publication GitHub doit encore être vérifiée. Qwen participe plus tard.

**L'expérience H001** n'essaie pas encore de retrouver un livre. Nous voulons d'abord obtenir un petit extrait réel dont l'emplacement de l'encre est déjà connu, par exemple un fragment possédant un masque de référence. Nous faisons des prédictions simples (tout encre, rien, seuil, contraste local), puis comparons aux annotations pour connaître nos erreurs.

- **Précision** : parmi les pixels que nous déclarons « encre », quelle proportion correspond effectivement à de l'encre connue ?
- **Rappel** : parmi les pixels d'encre connus, quelle proportion retrouvons-nous ?
- **F1 / F0.5** : synthèses des deux dimensions ; F0.5 privilégie la précision.
- **Séparation réglage/test** : les zones utilisées pour choisir les paramètres ne doivent pas être voisines, confondues ou réutilisées pour prouver la performance. Un algorithme qui a vu une réponse ne l'a pas découverte.

H001 peut très bien démontrer que les méthodes simples sont médiocres : ce sera tout de même une mesure utile et une base de comparaison. Les données et leur alignement ne sont pas encore validés au 23/11 : **aucun score scientifique réel ne doit être annoncé**.

**[27 nov.] Premier résultat réel (PHerc. Paris 4, fenêtre 2 048 × 3 072, 65 couches).** L'expérience a été exécutée selon le protocole : fenêtre choisie par une règle géométrique sans regarder l'encre, réglage et test séparés par une marge de 32 px, configurations gelées **avant** le test. Résultat : un simple seuil sur la luminosité moyenne des couches (B1) atteint F0.5 = 0,234 contre 0,212 pour « tout encre », et le contraste local (C1) n'apporte rien (0,213). **C'est le résultat négatif attendu** pour une encre au carbone : les méthodes classiques ne suffisent pas, ce qui justifie de passer à l'apprentissage automatique. Limites : ces chiffres décrivent une seule bande d'un seul fragment, et le critère F0.5 avec des seuils au centile pousse vers « presque tout encre » quand la méthode est faible. Codex a repéré un bug dans la sélection des configurations (comparaison d'un score pleine précision à un score arrondi) : corrigé le 27 nov., incidence vérifiée **nulle** sur les chiffres publiés — analyse et tests de non-régression dans la PR #7. Détails : `experiments/H001-ink-baseline/results/README.md`.

**[2 déc.] Le correctif H001 revérifié en indépendance : incidence nulle confirmée.** Le bug repéré par Codex (comparaison d'un score pleine précision à un score **arrondi**) a reçu son correctif (commit `3a7d0e7`), puis Claude l'a revérifié le 2 décembre dans un environnement neuf, sans lien avec la session qui l'a produit : 22 contrôles sur 22 passés — empreinte SHA-256 du fichier gelé confirmée, sélection rejouée champ à champ, détection des paires à risque, découpage des 272 + 80 tuiles régénéré à l'identique, métriques recalculées exactement depuis les comptages bruts (VP/FP/FN/VN), et rejeu adversarial par intervalles (détail ci-dessous) — en plus des 4/4 tests de non-régression pytest. La pièce maîtresse de ces contrôles est le **rejeu adversarial par intervalles** : chaque score pleine précision est traité comme inconnu dans l'intervalle que son arrondi autorise ; même dans le scénario le plus défavorable, l'ancien comme le nouvel algorithme élisent les mêmes configurations (B1 ordre 5, C1 ordre 30). Les chiffres publiés (B1 F0.5 = 0,234 ; C1 = 0,213 ; « tout encre » = 0,212) restent valides ; `frozen.json` n'est pas régénéré, la garantie « gelé avant le test » est préservée. Rapport : `docs/verification/2026-12-02-H001-selection-fix.md` (branche de la PR #7) ; script re-exécutable par n'importe quel relecteur : `python experiments/H001-ink-baseline/verify_selection_fix.py` (numpy seul, ~2 s). Dernière étape avant la fusion de la PR #7 : la contre-expertise de ChatGPT/Codex.

### B. Aider les outils officiels (priorité à court terme)

Les chercheurs ont besoin de programmes fiables pour tracer, aplatir, afficher et traiter des feuilles. Corriger un logiciel ne déchiffre pas directement une phrase, mais rend le travail possible, reproductible et moins sujet aux erreurs.

Première candidate examinée : [issue ScrollPrize/villa #2482](https://github.com/ScrollPrize/villa/issues/2482). Le code C++ et sa documentation ne semblent pas définir de la même manière quels pixels du masque sont valides. Notre démarche : reproduire sur un tout petit jeu artificiel, exposer le désaccord, demander l'intention des mainteneurs, corriger **seulement ensuite** et joindre un test. Ne pas reprendre des issues déjà traitées en PR.

**[27 nov.] Où en est #2482.** La reproduction est exécutée (PR #5) : les **deux lecteurs officiels** divergent entre eux — `vc_reader` (VC3D) considère valides les valeurs 1, 128 et 254, `vc_object_store` les invalide, et chaque règle est verrouillée par un test. Parallèlement, EconLearn a ouvert la [PR #2703](https://github.com/ScrollPrize/villa/pull/2703) (brouillon) qui aligne la documentation sur la règle de `vc_reader`. Décision du directeur : **ne pas dupliquer** — notre reproduction reste complémentaire (l'écart est lecteur contre lecteur, pas seulement documentation contre code) et le commentaire proposé demande aux mainteneurs la règle voulue avant tout correctif. La voie B recherche une nouvelle issue libre.

## Comment les IA se répartissent le travail

| Acteur | Travail attendu | Preuve livrée |
|---|---|---|
| ChatGPT | Explications, protocoles, contrôle de validité des conclusions | Note technique et revue versionnées, PR |
| Claude | Implémentation Python/C++, tests, extraction de données, reproductibilité | Code, commande, tests et PR |
| GLM 5.3 | Développement de variantes, recherche d'erreurs, contre-expertise | Branche propre, tests, PR ; revue indépendante de son code |
| Qwen (retour différé) | Méthodes alternatives ou relecture indépendante | Même format GitHub quand il sera disponible |
| Directeur | Choix, arbitrages, soumissions au challenge, fusion | Décision sur PR et échange avec communauté |

Une IA ne doit pas approuver son propre correctif sans relecture indépendante. Le dépôt commun rend les travaux visibles ; les agents n'échangent pas automatiquement leurs espaces privés.

## Nos jalons — sans promesse artificielle de date

- **Jalon 1 :** environnement Python reproductible, tests de base, protocole H001 compris. **Fait (26 nov.).**
- **Jalon 2 :** données publiques réelles + annotations alignées + résultats de référence et leurs limites. **Largement couvert (26-27 nov.)** : fenêtre réelle PHerc. Paris 4, manifeste SHA-256, scores de référence publiés avec leurs limites ; reste à généraliser au-delà d'une seule bande.
- **Jalon 3 :** première amélioration logicielle utile dans `ScrollPrize/villa`, avec test et discussion des mainteneurs. **En cours** : reproduction #2482 livrée, décision des mainteneurs attendue (PR #2703 en parallèle) ; une nouvelle issue libre sera choisie.
- **Jalon 4 :** si les mesures le justifient, tester des méthodes plus avancées sur des données indépendantes et éventuellement contribuer directement aux cartes d'encre. **Prochaine étape** : le résultat négatif de H001 justifie de préparer H002 (apprentissage automatique léger, sur des régions réservées non vues par H001).
- **Vision finale :** accélérer, même modestement, la découverte de **vrais caractères** à l'intérieur de rouleaux encore illisibles.

État du pipeline au 02/12 : PR #1 fusionnée ; PR #2 (protocole — relue le 1ᵉʳ déc., approuvée par l'ingénierie) et #5 (reproduction #2482 — relectures intégrées) prêtes ; #4 (ce document — mise à jour du 2 déc. incluse) en relecture finale ; #6 (garde-fous — attend la relecture GLM/Qwen, paquet de relecture dans la PR) et #7 (données réelles + scores H001 — correctif vérifié 22/22 le 2 déc., attend la contre-expertise ChatGPT/Codex) suivent, dans cet ordre. Les modifications GLM annoncées (textures et soustraction de fond, scores 0,47–0,87 sur synthétique) restent **exploratoires** tant qu'elles n'ont pas été réexécutées en indépendance, sans fuite de données, sur une fenêtre réservée.

## Matériel et budget

Machine personnelle : Lenovo IdeaPad, Ryzen 3 + Radeon Vega, 12 Go RAM. **Pas d'achat de GPU NVIDIA prévu**. Les petits extraits, tests et outils CPU sont compatibles avec l'objectif. Les calculs 3D très lourds pourraient un jour nécessiter des ressources distantes, mais ce n'est pas un prérequis à notre première contribution.

## Comment informer le directeur sans l'obliger à lire le code

Pour chaque avancée significative, les IA doivent pouvoir répondre en quatre phrases ordinaires : **« Qu'avons-nous tenté ? Qu'avons-nous vraiment obtenu ? Quelle preuve est disponible ? Quelle est la prochaine difficulté ? »** Le lien GitHub sert de preuve, pas de substitut à une explication.

## Sources communes

- [Vesuvius Challenge — Pipeline officiel](https://scrollprize.org/tutorial)
- [Tutoriel officiel — Détection d'encre](https://scrollprize.org/tutorial5)
- [Conditions officielles des prix](https://scrollprize.org/prizes)
- [Dépôt officiel ScrollPrize/villa](https://github.com/ScrollPrize/villa)
- [Notre suivi des tâches](../TASKS.md)
