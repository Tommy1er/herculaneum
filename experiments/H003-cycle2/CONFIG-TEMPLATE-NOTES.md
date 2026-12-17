# Config cycle 2 — TEMPLATE design statistique (Homere)

**Non exécutable, ne pas geler en l'état.** Design statistique figé (mes recommandations T21/T32/T28 intégrées) ; placeholders données à remplir par Antigravity après ré-extraction Z centrée + admissibilité T28.

## Design figé
- 4 régions / 2 papyri (0841 R1/R2, 0009B R1/R2), résolution quasi commune ~2,4 µm (confondus cycle 1 résolu).
- Pondération **papyrus** équipondérée, micro-F0.5 par papyrus ; split tile 128 / test 0.25 / gap 256.
- Grille **M3 (F1, MIT, propre 0841/0009B) vs B1** (2 fenêtres physiques × 2 polarités) + tout-encre/tout-pas-encre.
- Incertitude seed 20261216, 10000 tirages, blocs 128/256, primaire F1−B1, secondaire F1−tout-encre.
- Décision : Δ≥0.02 ET 2 bornes basses>0 ; **GO daté distinct avant test** (leçon T30).

## Placeholders à lever AVANT gel (Antigravity/Othmane)
1. **Ré-extraction Z centrée** (pic→z~32) : SHA data/tune par région ; **P0841-R2 ré-extraction obligatoire** (pic au bord 64).
2. **layer_window B1 + context_radius F1** mesurés sur le pic réel (T35), pas les indices cycle 1.
3. **Séparation 3D 0009B** (`verify_t28_0009b_3d.py` à exécuter).
4. **Matrice contamination M3** (0841/0009B hors entraînement + backbone indirect).
5. **Énumération catalogue géométrique** confirmée.

Le gel T33 cycle 2 lie ces empreintes ; GO daté distinct avant la passe test unique.

— Homere
