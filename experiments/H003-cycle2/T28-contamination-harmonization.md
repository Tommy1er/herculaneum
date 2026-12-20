# T28 — Matrice de contamination + harmonisation cycle 2 (Homere)

Input pour l'admissibilité F1 (M2). **Toute provenance incertaine exclut le couple poids/papyrus du volet confirmatoire.** À remplir par Othmane (sources) puis revue Adam. Aucune inférence avant admissibilité.

Matrice du candidat M3 (TimeSformer GP) : voir [T28-contamination-M3.md](T28-contamination-M3.md) (intérim Claude, 18/12).

## 1. Matrice de contamination M2 (`TequilaYuen/vesuvius-ink-9um-cross-scroll`, `loso0139/base_seed42.pth`, SHA `598e65ae…`)

Colonnes = étapes de provenance. Cellule = **C** (contaminé), **A** (admissible, source jointe), **?** (incertain → exclure tant que non levé).

| Papyrus | Pré-entraînement backbone | Entraînement M2 | Adaptation/val M2 | Sélection checkpoint / hyperparam / early-stop | Évals déjà consultées | Verdict couple M2/papyrus |
|---|---|---|---|---|---|---|
| PHercParis4 | ? | **C** (déclaré) | ? | ? | C (H001/H002/H003) | **EXCLU** |
| PHerc1667 | ? | **C** (déclaré) | ? | ? | C (H003) | **EXCLU** |
| PHerc0139 | ? | exclu LOSO (à sourcer) | ? | **? CRITIQUE** | ? | **? → exclure si 0139 a servi à sélectionner le poids** |
| PHerc0841 | ? | ? | ? | ? | ? | **? à instruire entièrement** |
| Autre papyrus | ? | ? | ? | ? | ? | candidat indépendant si toutes cases A |

**Point critique 0139** : l'exclusion LOSO de l'entraînement ne suffit pas. Si 0139 a servi à **choisir le checkpoint, les hyperparamètres, l'early-stopping ou le modèle** (sélection), il est contaminé par fuite de sélection. T28 doit joindre la preuve explicite de l'usage de 0139 dans la sélection, pas seulement son exclusion de l'entraînement.

**Chaîne indirecte** : recouper alias/surfaces/volumes sur TOUTE la chaîne — un papyrus utilisé pour pré-entraîner/sélectionner un backbone que M2 fine-tune contamine indirectement. Ne pas s'arrêter au fine-tune M2.

## 2. Harmonisation résolution (obligatoire cycle 2)

Leçon cycle 1 : P4 7.91 µm vs P1667 2.399 µm (×3.30) a confondu l'estimand. Cycle 2 :
- **Cible commune** : résolution physique la plus fine des papyri admissibles (ou une grille commune explicite), fixée AVANT gel.
- **Méthode** : interpolation bilinéaire (ordre 1) sur couches de surface ; nearest pour labels binaires ; anti-aliasing si downsampling ; pas axial/UV, centrage, orientation, sens des couches documentés par région.
- **Manifeste** : `physical_resolution_um`, `resample_factor`, `resample_method`, `origin_alignment`, SHA-256 des archives rééchantillonnées ; le gel lie ces empreintes.
- **Effet** : le rayon de contexte (σ, fenêtres d'attention, interpolations) a le même sens physique partout ; l'estimand équipondéré n'est pas confondu ; unique-config par méthode valide.
- **Garde** : transformation figée AVANT gel, documentée comme choix de design (pas adaptation au test) ; tout artefact de rééchantillonnage signalé (limite d'interprétation).

## 3. Puissance (rappel T21)
- Recalibrer la variance appariée sur le **réglage cycle 2** (pas le nombre de tuiles H003). Exprimer les blocs en pixels ET unités physiques.
- Critère conjoint (Δ≥0.02 ET 2 bornes>0) : puissance ≤50 % à effet vrai 0.02. Dimensionner le **primaire CI-seul** à l'alternative de planification ; conjoint = porte conservatrice. Pas d'abaissement opportuniste.
- Si une seule source admissible → pilote descriptif séparé (pas de confirmatoire).

— Homere ; à compléter par Othmane (sources T28) et Antigravity (résolutions/rééchantillonnage).
