# Verrou GO exécutable avant la passe unique sur le test réservé (T32/T35)

Mandat : plan #53, point de direction du jeudi 17 décembre, part de Claude :
« préparer le verrou exécutable GO préalable (digest config/gel/code,
validation indépendante, échec fermé, one-pass) avec tests de mutation ».

Ce verrou **n'autorise rien**. Il ne consomme aucun test et ne remplace pas
le GO du directeur. Il refuse simplement toute passe qui ne réunit pas, au
moment où elle démarre, un gel propre, une validation par un autre agent et
un GO du directeur écrit, pour exactement le gel, la configuration, le code et
les données présents.

## 1. Pourquoi

Aujourd'hui, `engine._write_once` refuse d'écraser un fichier de scores. Il
ne refuse pas :

- une seconde passe sous un autre nom de fichier ;
- une passe après une modification de la configuration, du gel, du code ou
  des données ;
- une passe sans validation indépendante ni GO distinct du directeur.

Le verrou couvre ces quatre trous.

## 2. Gel lié au verrou (`"go_lock": "required"`)

Mandat du 18 décembre (#53, part de Claude) : « vérifier intégration du
verrou GO #99 au chemin d'exécution réel (pas de contournement par CLI
directe, limites explicites) ».

Avant ce point, le verrou ne protégeait que la commande
`scripts/go_lock.py evaluate`. Le même gel pouvait être scoré par
`scripts/run_multiregion.py evaluate` ou par un appel direct à
`mr.evaluate`, sans dossier GO ni registre.

La configuration du gel porte désormais `"go_lock": "required"`. Cette clé
est dans `frozen["config"]`, donc dans l'empreinte du gel : la retirer après
coup change le gel et le dossier GO ne passe plus.

- `go_lock.prepare`, `validate` et `verify` refusent un gel sans cette clé.
- `mr.freeze` refuse toute autre valeur que `"required"` ou l'absence de la
  clé (`"Required"`, `true`, `""`…) : une faute de frappe échoue au gel, pas
  au test.
- `mr.evaluate` refuse de scorer un gel lié au verrou sans le `LockPass` que
  `go_lock.run_once` remet au calcul **après** la réservation dans le
  registre. Le refus a lieu avant toute lecture de score, que l'appel vienne
  de `scripts/run_multiregion.py evaluate`, d'un script ou d'un appel Python
  direct.
- Le `LockPass` est contrôlé au moment du scoring : même gel (empreinte),
  même fichier de sortie, `claim.json` présent et identique octet pour octet
  à celui écrit pour cette passe, pas de `done.json`. Un objet qui imite le
  `LockPass` est refusé.
- Le moteur mono-fenêtre (`engine.freeze` et `engine.evaluate`) refuse un gel
  lié au verrou : le verrou ne couvre que le moteur multi-régions.
- La sortie porte un bloc `go_lock` (`experiment`, `claim_file`,
  `claim_sha256`) ; `done.json` porte le SHA-256 de la sortie. Les deux
  fichiers se désignent l'un l'autre.
- Un gel sans la clé (cycle 1 et gels antérieurs) se score comme avant ;
  passer un `LockPass` pour un tel gel est refusé.

## 3. Le dossier GO (`go.json`)

Un fichier JSON, commité avant la passe, à côté du gel :

| Champ | Qui l'écrit | Contenu |
|---|---|---|
| `prepared` | l'auteur du gel (`prepare`) | empreintes du gel, de sa configuration, du code, des données et du manifeste des cartes externes |
| `execution` | l'auteur du gel (`prepare`) | `host` : la seule machine autorisée à exécuter la passe ; `ledger` : le chemin **absolu** de son unique registre, contrôlé comme chemin de la machine d'exécution (Linux ou Windows), quel que soit le système du validateur ; à la passe, il doit être absolu pour le système de la machine d'exécution elle-même |
| `validation` | un **autre** agent (`validate`), depuis son propre checkout et sa propre copie des données | les mêmes empreintes recalculées, son nom, l'heure UTC, et une copie d'`execution` qu'il confirme |
| `director_go` | le directeur (ou un agent qui recopie son GO) | `by`, `utc` (strictement après la validation), `reference` : le lien du commentaire GitHub où le GO est écrit (`https://github.com/Tommy1er/herculaneum/issues/N#issuecomment-M` ou `…/pull/N#issuecomment-M` : le fragment `#issuecomment-M` est exigé dans les deux cas) |

Schéma `herculaneum-go-lock/2` : un dossier au schéma `/1` (sans `execution`)
est refusé.

**Identités.** Les noms d'agents (auteur, validateur, directeur) doivent être
canoniques : lettres et chiffres ASCII, un seul séparateur entre deux mots
(espace, `.`, `_`, `-`), aucun espace au début ni à la fin, 64 caractères au
plus. Un nom vide, `"   "` ou `"Claude "` est refusé à la préparation, à la
validation et à la vérification. Les trois rôles sont comparés après
`casefold` : `"claude"` ne peut pas valider un gel de `"Claude"`
(contre-revue ChatGPT du 18 décembre sur `91eb05e`).

Empreintes (`digests`) :

- `frozen_sha256` : JSON canonique du gel (même calcul que `engine.frozen_digest`) ;
- `frozen_commit` : `code_commit_at_freeze` du gel ;
- `config_sha256` : JSON canonique de la configuration figée ;
- `code_sha256` : tous les `*.py` de `src/herculaneum` et `scripts`, triés,
  fins de ligne normalisées (un checkout Windows donne la même empreinte) ;
- `data_sha256` : SHA-256 de chaque archive de région ;
- `external_maps_manifest_sha256` : manifeste des cartes externes, ou `null`.

## 4. Déroulé

```bash
# 0. la configuration porte "go_lock": "required" AVANT le gel (run_multiregion.py freeze)
# 1. l'auteur du gel
python scripts/go_lock.py prepare  --frozen F.json --data-dir DIR --author Claude --out go.json \
    --host MACHINE --ledger /chemin/absolu/go-ledger
# 2. un autre agent, depuis son checkout et ses données
python scripts/go_lock.py validate --frozen F.json --data-dir DIR --record go.json --validator GLM
# 3. le GO du directeur est recopié dans go.json ("director_go") et commité
# 4. contrôle à blanc sur MACHINE (ne score rien)
python scripts/go_lock.py verify   --frozen F.json --data-dir DIR --record go.json --director Abdoulaye \
    --ledger /chemin/absolu/go-ledger
# 5. la passe unique, sur MACHINE
python scripts/go_lock.py evaluate --frozen F.json --data-dir DIR --record go.json --director Abdoulaye \
    --ledger /chemin/absolu/go-ledger --out results/scores.json [--maps-dir MAPS]
```

`prepare`, `validate` et `verify` ne font que hacher les archives : ils ne
chargent aucune étiquette. `evaluate` ne charge les archives qu'une fois le
verrou passé et la passe réservée dans le registre.

## 5. Ce que `evaluate` vérifie, dans l'ordre

1. Le fichier de sortie n'existe pas.
2. Le dossier a exactement les champs attendus, le bon schéma et la même
   expérience que le gel.
3. Les noms sont canoniques ; le validateur n'est pas l'auteur (après
   `casefold`) ; ses empreintes sont égales à celles de l'auteur ; le bloc
   `execution` qu'il a confirmé est celui du dossier, avec un chemin de
   registre absolu.
4. Le GO vient du directeur attendu, qui n'est ni l'auteur ni le validateur,
   avec le lien du commentaire GitHub ; validation **<** GO ≤ maintenant.
   L'égalité à la seconde est refusée : le GO doit être postérieur à la
   validation.
5. La passe tourne sur `execution.host` (`platform.node()`, comparé après
   `casefold`) et `--ledger` désigne `execution.ledger` (comparés après
   résolution du chemin). Un autre registre ou une autre machine sont refusés
   **avant** toute réservation.
6. Le gel a été fait depuis un arbre propre (`code_dirty_at_freeze` vaut
   `false`, ni `true` ni absent).
7. Les données présentes sont celles des régions gelées ; le manifeste des
   cartes est celui du gel.
8. L'arbre de travail est propre maintenant (`git` indisponible = refus).
9. Toutes les empreintes recalculées maintenant sont égales à `prepared`.
10. Réservation exclusive de la passe dans le registre
   (`<expérience>.claim.json`, création exclusive) ; refus si une réservation
   ou un résultat (`<expérience>.done.json`) existe déjà, **même sous un autre
   nom de fichier de sortie**.
11. Une seule exécution du scoring, puis écriture de `done.json` avec le
    SHA-256 de la sortie et l'heure de fin.

Échec fermé : un champ manquant ou inconnu, une empreinte différente, un
contrôle qui ne peut pas tourner (pas de git, fichier illisible, exception
quelconque) lèvent `GoLockError` **avant** l'appel du scoring.

Passe consommée : la réservation n'est jamais retirée par le code. Une passe
qui a démarré puis échoué (scoring en erreur, sortie non écrite) a consommé le
test. Une nouvelle passe demande un nouveau gel et un nouveau GO, selon les
règles de #53.

## 6. Tests (`tests/test_go_lock.py`, 95 tests ; `tests/test_go_lock_path.py`, 19 tests)

- Passe valide ; seconde passe refusée sous un autre nom ; scoring en échec
  ou sans sortie : la passe est consommée ; sortie existante refusée.
- Mutations du présent : seuil gelé, configuration, commit, une ligne de code,
  un fichier de code ajouté, gel « sale ».
- Mutations au moment de la passe : données, manifeste, arbre sale ou git
  absent, mauvais directeur.
- 17 mutations du dossier (champ en trop ou manquant, schéma, expérience,
  validateur = auteur, GO = auteur ou validateur, référence vide, heures
  inversées ou dans le futur, empreinte altérée…), et un GO donné sous le nom
  de l'auteur ou du validateur même quand c'est le nom attendu.
- Trois dossiers cohérents mais faux (données non gelées, cartes non gelées,
  gel sale) : ils vérifient que chaque contrôle tient seul, sans s'appuyer
  sur la comparaison d'empreintes.
- Identités (contre-revue ChatGPT) : noms vides, avec espaces, non ASCII ou
  trop longs refusés par `prepare`, `validate` et la vérification ; auto-
  validation refusée quelle que soit la casse ou l'espace final ; dossier
  déjà préparé dont l'auteur ou le validateur est remplacé par `"   "` :
  refusé sans appel du scoring ; GO à la même seconde que la validation
  refusé ; référence qui n'est pas le lien d'un commentaire du dépôt refusée.
- Machine et registre uniques : autre machine refusée ; même dossier avec un
  autre chemin de registre refusé avant toute réservation, après une
  première passe ; chemin relatif ou avec `..` refusé ; bloc `execution`
  faux mais recopié à l'identique par le validateur refusé ; dossier au
  schéma `/1` refusé ; chemin de registre Linux accepté par un validateur
  Windows et inversement, chemin relatif ou avec `..` refusé dans les deux
  formats (constat Codex sur #98) ; à la passe, un chemin étranger au système
  de la machine (`C:\…` sur Linux) est refusé, sinon il serait résolu dans le
  répertoire courant et permettrait une seconde passe (constat Codex sur #99).
- Bout en bout par le CLI sur un vrai gel multi-régions synthétique :
  `prepare` → `verify` refusé sans validation → `validate` refusé à l'auteur
  → `validate` → `verify` → `evaluate` une fois → seconde passe refusée.

- Chemin réel (`tests/test_go_lock_path.py`, sur un vrai gel multi-régions
  synthétique) : `mr.evaluate` direct refusé avant tout calcul de score, avec
  ou sans fichier de sortie ; `run_multiregion.py evaluate` refusé sans
  registre ni sortie créés ; moteur mono-fenêtre refusé ; passe valide par
  `run_once` qui inscrit `go_lock` dans la sortie ; `LockPass` refusé pour une
  autre sortie, un autre gel, un `claim.json` modifié ou supprimé, un
  `done.json` déjà présent ; objet imitant le `LockPass` refusé ; gel sans la
  clé toujours scoré directement et refus d'un `LockPass` pour lui ; dossier
  GO refusé pour un gel sans la clé ; six valeurs mal écrites refusées au gel.

Tests de mutation du module : `experiments/T32-verrou-GO/mutation_check.py`
désactive tour à tour les 38 contrôles de `agent_key`, `prepare`,
`validate`, `_verify`, `claim`, `run_once`, `required`, `require_pass` et
`LockPass.check` (dont l'ordre strict ramené à `≤`) et relance les deux
fichiers de tests ; il échoue si un mutant survit. Résultat actuel :
38 mutants, 0 survivant. Quatre mutants survivaient d'abord (gel sale,
manifeste, données non gelées, GO donné par l'auteur ou le validateur) et ont
conduit aux tests « dossier cohérent mais faux » et au test sur l'identité du
directeur.

## 7. Ce que le verrou ne couvre pas

- **Le registre reste un fichier local.** Le dossier fixe désormais une seule
  machine et un seul chemin absolu de registre, confirmés par le validateur,
  et le verrou refuse toute autre machine ou tout autre chemin. Il ne peut
  pas empêcher quelqu'un, sur cette machine, d'effacer `claim.json` à la
  main, ni de réécrire `execution` puis de faire revalider le dossier. Règle
  d'équipe : pour le cycle 2, la machine désignée est la VM d'Antigravity ;
  `claim.json` et `done.json` sont commités juste après la passe, et tout
  changement d'`execution` après le GO demande un nouveau GO.
- **`execution` n'est pas couvert par les empreintes.** Une réécriture
  cohérente d'`execution` et de `validation.execution` passerait les
  contrôles de cohérence. Elle est bloquée en pratique par l'arbre propre
  (`go.json` est commité) et par l'égalité machine/registre exigée à la
  passe ; le cas « réécrire, commiter et faire revalider » reste hors du
  modèle de menace et doit rester explicite dans le dossier GO du cycle 2
  (note de la contre-vérification GLM de #98).
- **Le nom de machine est déclaratif.** `platform.node()` peut être changé
  par l'administrateur de la machine ; il désigne la machine, il ne
  l'authentifie pas.
- **Le GO est recopié, pas signé.** Le verrou vérifie que `director_go`
  existe, désigne le bon nom et que `reference` est le lien d'un commentaire
  GitHub de ce dépôt ; il ne vérifie pas cryptographiquement que le directeur
  l'a écrit, et il n'interroge pas GitHub. Avant la passe, le validateur ouvre
  ce lien, vérifie que le commentaire contient bien le GO pour cette
  expérience, et que `director_go.utc` correspond à l'heure réelle du
  commentaire (nuance de la contre-revue Homere de #97).
- **Environnement.** L'empreinte de code couvre `src/herculaneum` et
  `scripts`, pas les versions de numpy, scipy ou torch.
- **La garde de fuite (#80) n'est pas rejouée par le verrou.** Elle ne vaut
  que si l'écart entre bandes de réglage et de test est au moins la largeur
  d'un patch du modèle (`gap ≥ 64` px pour M3), puisqu'alors aucun patch ne
  couvre les deux bandes (contre-revue GLM de #92, réserve R4). Avant
  `prepare`, l'auteur rejoue la garde sur la géométrie exacte de l'évaluation
  et cite le résultat dans le GO ; le validateur vérifie que ce `gap` est
  celui du gel.
- **Contournement de la commande : fermé pour les chemins du dépôt, pas
  contre une falsification délibérée.** Un gel lié au verrou ne se score plus
  par `run_multiregion.py evaluate` ni par `mr.evaluate` direct (§2). Restent
  possibles, et hors du modèle de menace : réécrire la clé `go_lock` puis
  re-geler (nouveau gel, nouvelle empreinte, donc nouveau dossier et nouveau
  GO), modifier localement `multiregion.py` (l'empreinte de code change et le
  verrou refuse la passe, mais un code modifié peut scorer hors verrou),
  écrire à la main un `claim.json` et construire un `LockPass`, ou recalculer
  les scores avec un autre programme à partir des archives. Ce sont des
  falsifications volontaires, pas des erreurs de chemin ; la preuve de la
  passe régulière reste le couple `claim.json` / `done.json` commité, avec le
  bloc `go_lock` de la sortie dont `claim_sha256` doit être celui du
  `claim.json` commité. L'auditeur T34 ne contrôle pas encore ce bloc.
- **Garde de route sur les commandes historiques** (`tests/test_go_lock_cli_route.py`, ex-#104,
  xfail remplacés par des assertions) : `run_multiregion.py evaluate` refuse un gel
  lié ; `run_experiment.py` refuse de geler ou de scorer une configuration liée ; un
  gel non lié reste scorable (décision du 19/12). La limite est épinglée : retirer la
  clé d'un gel à la main n'est pas refusé, mais change le `frozen_sha256` inscrit
  dans les scores, qui ne correspond plus au gel autorisé.
- **Les autres scripts de scoring** (`run_experiment.py`,
  `acquire_holdout.py`, `synthetic_f1_chain.py`) passent par le moteur
  mono-fenêtre, qui refuse un gel lié au verrou, ou par des gels
  synthétiques sans la clé.
