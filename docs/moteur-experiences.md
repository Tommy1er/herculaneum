# Moteur d'expériences sur données réelles (T18)

Code : `src/herculaneum/engine.py`, commande : `scripts/run_experiment.py`, modèle de configuration : `experiments/templates/real-window.config.json`.

## Ce que fait le moteur

Il généralise le protocole H001 en deux étapes, pour toutes les méthodes du registre : B1 et C1 (H001), puis `glm_background`, `glm_texture` et `glm_combination` (prototype GLM, #12) et `glm_norm_contrast` (variante T15, voir `experiments/H001-ink-baseline/G1-normalized-contrast.md`).

```
python scripts/run_experiment.py check    --config CONFIG.json --data FENETRE.npz --sha256 <empreinte T17>
python scripts/run_experiment.py freeze   --config CONFIG.json --data FENETRE.npz --sha256 <empreinte T17> --out results/frozen.json
git add results/frozen.json && git commit -m "Freeze ..."   # avant toute évaluation
python scripts/run_experiment.py evaluate --data FENETRE.npz --frozen results/frozen.json --out results/scores.json
python scripts/run_experiment.py uncertainty --frozen results/frozen.json --scores results/scores.json --out results/uncertainty.json
```

1. **Gel** sur la seule zone de réglage : pour chaque candidat de la grille, seuil aux centiles 1 à 99, critère F0,5 (T05), premier candidat gagnant en cas d'égalité.
2. **Évaluation unique** sur la zone de test : précision, rappel, F1, F0,5, comptages VP/FP/FN/VN, AP, et références « tout encre » et « rien ».

**AP et égalités.** Les couches uint8 donnent des scores très quantifiés (et les méthodes GLM écrêtent à 0 et 1) : beaucoup de pixels ont exactement le même score. Le moteur calcule donc l'AP par paliers de score égal (`metrics.average_precision_tied`), qui ne dépend pas de l'ordre des pixels. L'ancienne fonction `average_precision` départage les égalités par position dans l'image ; elle reste utilisée par la démonstration synthétique de #12, pour que ses chiffres publiés restent reproductibles.

**Polarité.** `glm_background` ne détecte nativement que l'encre plus sombre que son voisinage. Le moteur lui ajoute `polarity` (même convention que B1 et C1 : +1 = encre plus claire, −1 = plus sombre, −1 par défaut = comportement GLM d'origine), car la polarité de l'encre sur données réelles n'est pas connue d'avance : sur la fenêtre H001, B1 a retenu −1 et C1 +1.

## Garde-fous vérifiés par les tests (`tests/test_engine.py`)

- Le gel ne reçoit jamais les étiquettes de test : elles sont effacées avant tout calcul. Inverser les étiquettes de la bande de test ne change pas le fichier gelé.
- Le gel refuse un écart (`gap`) inférieur au plus grand rayon de filtre de la grille.
- L'évaluation vérifie le SHA-256 des données et le découpage, et refuse d'écraser un fichier de scores existant.
- Le fichier gelé et le fichier de scores notent le commit **et** si des fichiers suivis étaient modifiés (`code_dirty_at_freeze`, `code_dirty_at_evaluation`) : un résultat n'est reproductible depuis son commit que si cette valeur est `false`.
- Les quatre méthodes GLM du moteur donnent exactement les mêmes cartes que `herculaneum.baselines`.

## Frontière avec T17 (Antigravity, issue #16)

Le moteur ne télécharge rien. T17 livre la fenêtre réservée au format H001 : un `.npz` avec `volume` (uint8, Z×H×W), `ink` et `supervision` (0/1, H×W), et son SHA-256 dans le manifeste. Le moteur la consomme avec `--sha256`.

## Coût mesuré

Fenêtre de la taille de H001 (65 × 2 048 × 3 072, données simulées) et grille du modèle (64 candidats, polarité GLM comprise), sur 4 cœurs : gel en 53 s, évaluation en 4 s, mémoire maximale 0,9 Go. Le Lenovo (12 Go) suffit largement.

Le bloc `glm_norm_contrast` du modèle ajoute 24 candidats. La méthode coûte les mêmes 3 filtres gaussiens par candidat que `glm_combination` : mesuré à ~0,9 s par candidat sur une couche pleine 2 048 × 3 072 (environnement CI, 4 cœurs), soit environ +21 s au gel sur la grille du modèle.

## Limites

- Les échelles fixes du prototype GLM (`ink_scale`, `scale`) avaient été choisies sur données synthétiques dans [0, 1]. Sur données réelles, l'image est ramenée dans [0, 1] par division par 255, et la grille propose plusieurs échelles, choisies sur la zone de réglage.
- Une seule fenêtre donne une seule mesure. L'incertitude par blocs (T16, #14) est branchée : `evaluate` enregistre les comptages par tuile de test, et la commande `uncertainty` applique le plan gelé. Le mode d'emploi complet se trouve dans [`execution-T18.md`](execution-T18.md).
