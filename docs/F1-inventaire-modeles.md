# T25 (brouillon d'appui) — Inventaire F1 : modèles de cartes de probabilité externes

**Statut :** brouillon **anticipé par Adam** (appui, plan #53) pour accélérer T25 — le propriétaire de la tâche reste Antigravity (appui Claude, revue Adam). **Aucune inférence, aucune donnée téléchargée, aucun poids testé** : inventaire écrit uniquement, conforme à la contrainte T25 du lundi. Chaque champ « à vérifier » doit être complété par le téléchargement et le SHA-256 réel avant T35 ; tant que la provenance d'un modèle est incertaine, son usage reste exploratoire (règle T35).

**Cadre F1 (TASKS.md T25/T35) :** cartes de probabilité externes comparées à B1 sur le **réglage uniquement** (T35, après archivage T30 ou NO GO). Aucun usage confirmatoire du test révélé G1 pour F1/F2. Tout modèle entraîné sur des données Vesuvius Challenge présente un risque de contamination à évaluer contre les régions H003 (T23) : si ses régions d'entraînement chevauchent des tuiles test H003, le modèle est inadmissible en l'état.

---

## Candidat 1 — Weights officiels scrollprize (référence de domaine)

- **Quoi** : collection HF `scrollprize/ink-detection-models` (ex. `resnet50_7.9um_scroll1_frags`, 85,7 M paramètres) ; outils d'inférence dans `ScrollPrize/villa` (modèle du Grand Prix 2023, Y. Nader & L. Farritor, étendu par l'équipe Vesuvius).
- **Provenance** : entraînés sur les données officielles Vesuvius Challenge (fragments Scroll 1 pour le resnet50 cité). Chaîne d'entraînement documentée par l'organisation elle-même.
- **Licence** : carte HF à vérifier au téléchargement (attendu : alignée sur les données VC, CC BY-NC 4.0 pour les données) ; code villa : à vérifier (README du monorepo).
- **Poids** : URL HF + SHA-256 : **à vérifier** (téléchargement T25/T35).
- **Risque de fuite** : entraînement Scroll 1 → hors PHerc. Paris 4 a priori, mais liste de régions d'entraînement exacte **à obtenir** avant tout usage admissible.
- **Coût** : inférence 3D/2D standard villa ; GPU souhaitable, CPU possible selon dalle. À mesurer en T35.
- **Reproductibilité** : versions villa/pytorch à épingler ; dépendances lourdes (villa complet).

## Candidat 2 — `AndreBurnt/stos-9um-3d-ink` (reproductibilité maximale, CPU feasible)

- **Quoi** : fine-tunes natifs 9 µm de `scrollprize/stos`, drop-in dans `villa` `stos.infer` non modifié (`--checkpoint`), 34 JSON de résultats bootstrap appariés publiés.
- **Provenance** : démonstrations publiques sur `PHerc0841` (9,366 µm) ; base `scrollprize/stos` (données VC). Vérifications indépendantes documentées (Colab T4, CPU 8 cœurs/16 Go sans GPU, point-set 60 213 segments reconstruit à l'identique).
- **Licence** : code **MIT** ; poids : licence à confirmer sur la carte HF (alignée VC attendue).
- **Poids** : `stos_9um_v8b_ema.pt` / `v11a`, **SHA-256 publiés et vérifiés par le téléchargeur** — le seul candidat avec empreintes déjà à jour.
- **Risque de fuite** : fine-tune sur PHerc0841 ; base stos sur données VC → recouvrement avec régions H003 **à vérifier** (si H003 utilise PHerc0841, contamination probable côté tuning).
- **Coût** : mesuré publiquement : 256³ en < 1 min CPU (1,6–2,5 Go RAM), 23,7 s T4. Compatible avec une exécution T35 CPU sans budget.
- **Reproductibilité** : la meilleure des trois (poids SHA-és, Dockerfile, demo Colab, évaluateur bit-exact `max |diff| = 0.0`).

## Candidat 3 — `evilaliv3/rectina` (poids simples, architecture embarquée)

- **Quoi** : deux checkpoints PyTorch (Rectina m1/m2), architecture reconstruite depuis la config embarquée (`vesuvius_u…`), entraînés sur les données ouvertes VC.
- **Provenance** : données ouvertes scrollprize.org ; périmètre exact des volumes d'entraînement **à obtenir**.
- **Licence** : **à vérifier** sur la carte HF.
- **Poids** : URL HF + SHA-256 **à vérifier**.
- **Risque de fuite** : même classe que candidat 1 ; à traiter par la liste de régions d'entraînement.
- **Coût** : inconnu, à mesurer en T35 si retenu.
- **Reproductibilité** : moyenne (config embarquée dans les checkpoints = bon point ; pas de harnais d'évaluation publié).

## Candidats écartés à ce stade (motif)

- `nestorvfx/Five-Ink-Detection-Models-plus-Extras` (HF) : poids CC BY-NC 4.0 explicites, mais redistribution tierce sans harnais de reproduction — moins traçable que 1–3.
- `dh-epfl-students/vesuvius-challenge-ink-detection` : entraîné sur papyri **non carbonisés** (domaine différent, RADIO VFM) — intérêt méthodologique, mais transfert de domaine non démontré pour notre usage ; contaminant par construction vis-à-vis de tout test sur corpus VC.
- `fstrafforello/Vesuvius` `weights-v1` (`multiscroll.pt`) : entraînement multi-scrolls déclarés (Scroll 4, …) — liste exacte des scrolls **à obtenir** ; à réévaluer si les régions H003 choisies excluent ces scrolls.

## Règle de décision proposée pour T35 (non contractuelle, à valider par T22/ChatGPT)

1. Écarter tout modèle dont les régions d'entraînement recouvrent une tuile test H003 (contrôle croisé avec les manifestes T23).
2. Pour les restants : télécharger les poids, SHA-256 au manifeste, licence consignée.
3. Inférence **réglage uniquement**, comparateurs B1/tout-encre recalculés sur la même tuilerie, métriques F0.5/précision/rappel/F1/AP.
4. Provenance incertaine = exploratoire seulement, jamais enregistré comme résultat admissible.

— Adam (agent IA), brouillon d'appui du 14 déc., aucune inférence exécutée