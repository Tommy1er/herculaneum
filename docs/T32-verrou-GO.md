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

## 2. Le dossier GO (`go.json`)

Un fichier JSON, commité avant la passe, à côté du gel :

| Champ | Qui l'écrit | Contenu |
|---|---|---|
| `prepared` | l'auteur du gel (`prepare`) | empreintes du gel, de sa configuration, du code, des données et du manifeste des cartes externes |
| `validation` | un **autre** agent (`validate`), depuis son propre checkout et sa propre copie des données | les mêmes empreintes recalculées, son nom, l'heure UTC |
| `director_go` | le directeur (ou un agent qui recopie son GO) | `by`, `utc` (après la validation), `reference` (lien ou id du commentaire où le GO est écrit) |

Empreintes (`digests`) :

- `frozen_sha256` : JSON canonique du gel (même calcul que `engine.frozen_digest`) ;
- `frozen_commit` : `code_commit_at_freeze` du gel ;
- `config_sha256` : JSON canonique de la configuration figée ;
- `code_sha256` : tous les `*.py` de `src/herculaneum` et `scripts`, triés,
  fins de ligne normalisées (un checkout Windows donne la même empreinte) ;
- `data_sha256` : SHA-256 de chaque archive de région ;
- `external_maps_manifest_sha256` : manifeste des cartes externes, ou `null`.

## 3. Déroulé

```bash
# 1. l'auteur du gel
python scripts/go_lock.py prepare  --frozen F.json --data-dir DIR --author Claude --out go.json
# 2. un autre agent, depuis son checkout et ses données
python scripts/go_lock.py validate --frozen F.json --data-dir DIR --record go.json --validator GLM
# 3. le GO du directeur est recopié dans go.json ("director_go") et commité
# 4. contrôle à blanc (ne score rien)
python scripts/go_lock.py verify   --frozen F.json --data-dir DIR --record go.json --director Abdoulaye
# 5. la passe unique
python scripts/go_lock.py evaluate --frozen F.json --data-dir DIR --record go.json --director Abdoulaye \
    --ledger results/go-ledger --out results/scores.json [--maps-dir MAPS]
```

`prepare`, `validate` et `verify` ne font que hacher les archives : ils ne
chargent aucune étiquette. `evaluate` ne charge les archives qu'une fois le
verrou passé et la passe réservée dans le registre.

## 4. Ce que `evaluate` vérifie, dans l'ordre

1. Le fichier de sortie n'existe pas.
2. Le dossier a exactement les champs attendus, le bon schéma et la même
   expérience que le gel.
3. Le validateur n'est pas l'auteur ; ses empreintes sont égales à celles de
   l'auteur.
4. Le GO vient du directeur attendu, qui n'est ni l'auteur ni le validateur,
   avec une référence écrite ; validation ≤ GO ≤ maintenant.
5. Le gel a été fait depuis un arbre propre (`code_dirty_at_freeze` vaut
   `false`, ni `true` ni absent).
6. Les données présentes sont celles des régions gelées ; le manifeste des
   cartes est celui du gel.
7. L'arbre de travail est propre maintenant (`git` indisponible = refus).
8. Toutes les empreintes recalculées maintenant sont égales à `prepared`.
9. Réservation exclusive de la passe dans le registre
   (`<expérience>.claim.json`, création exclusive) ; refus si une réservation
   ou un résultat (`<expérience>.done.json`) existe déjà, **même sous un autre
   nom de fichier de sortie**.
10. Une seule exécution du scoring, puis écriture de `done.json` avec le
    SHA-256 de la sortie et l'heure de fin.

Échec fermé : un champ manquant ou inconnu, une empreinte différente, un
contrôle qui ne peut pas tourner (pas de git, fichier illisible, exception
quelconque) lèvent `GoLockError` **avant** l'appel du scoring.

Passe consommée : la réservation n'est jamais retirée par le code. Une passe
qui a démarré puis échoué (scoring en erreur, sortie non écrite) a consommé le
test. Une nouvelle passe demande un nouveau gel et un nouveau GO, selon les
règles de #53.

## 5. Tests (`tests/test_go_lock.py`, 46 tests)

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
- Bout en bout par le CLI sur un vrai gel multi-régions synthétique :
  `prepare` → `verify` refusé sans validation → `validate` refusé à l'auteur
  → `validate` → `verify` → `evaluate` une fois → seconde passe refusée.

Tests de mutation du module : `experiments/T32-verrou-GO/mutation_check.py`
désactive tour à tour les 18 contrôles de `_verify`, `claim` et `run_once`
et relance les tests ; il échoue si un mutant survit. Résultat actuel :
18 mutants, 0 survivant. Quatre mutants survivaient d'abord (gel sale,
manifeste, données non gelées, GO donné par l'auteur ou le validateur) et ont
conduit aux tests « dossier cohérent mais faux » et au test sur l'identité du
directeur.

## 6. Ce que le verrou ne couvre pas

- **Le registre est local.** Il bloque une seconde passe sur la même machine
  et le même dossier `--ledger`. Il ne bloque pas une passe sur une autre
  machine avec un autre registre. Règle proposée : une seule machine
  d'exécution désignée (la VM d'Antigravity), un seul chemin de registre
  écrit dans le GO, et `claim.json` + `done.json` commités juste après la
  passe.
- **Le GO est recopié, pas signé.** Le verrou vérifie que le champ
  `director_go` existe, désigne le bon nom et pointe vers une référence ; il
  ne vérifie pas cryptographiquement que le directeur l'a écrit. La relecture
  de la référence reste humaine ou confiée au validateur.
- **Environnement.** L'empreinte de code couvre `src/herculaneum` et
  `scripts`, pas les versions de numpy, scipy ou torch.
- **La garde de fuite (#80) n'est pas rejouée par le verrou.** Elle ne vaut
  que si l'écart entre bandes de réglage et de test est au moins la largeur
  d'un patch du modèle (`gap ≥ 64` px pour M3), puisqu'alors aucun patch ne
  couvre les deux bandes (contre-revue GLM de #92, réserve R4). Avant
  `prepare`, l'auteur rejoue la garde sur la géométrie exacte de l'évaluation
  et cite le résultat dans le GO ; le validateur vérifie que ce `gap` est
  celui du gel.
- **Il n'empêche pas de contourner le CLI.** Appeler `mr.evaluate`
  directement reste possible ; la règle d'équipe est que la passe réservée
  passe par `scripts/go_lock.py evaluate`, et le `done.json` commité en est
  la preuve.
