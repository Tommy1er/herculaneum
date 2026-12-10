# Biais des datasets Vesuvius Challenge et ATLAS-15k

*Document de référence — 10 décembre 2026. Analyse interne HERCULANEUM.*

Ce document synthétise les biais structurels des données ouvertes du Vesuvius Challenge et du dataset communautaire ATLAS-15k. Il sert de garde-fou pour l’interprétation des expériences et le design des protocoles (T15–T17, évaluation GLM, etc.).

---

## 1. ATLAS-15k (Qualzz20)

**Contenu** : 14 678 patches de surface **recto** tracés sur 28 papyrus des données ouvertes, ~2 306 cm² au total.

### Biais principaux

| Biais | Observation | Impact |
|-------|-------------|--------|
| **Déséquilibre extrême entre papyrus** | PHerc0800 : 2 022 patches ; PHerc1447 : 1 477 ; PHerc0175A : 1 323. À l’opposé : PHerc1451 : 6 ; PHerc0490A : 9 ; PHerc0268 : 22. | Tout modèle ou statistique globale est dominé par quelques volumes. |
| **Recto uniquement** | Explicitement limité au côté écriture. | Aucune information verso ; biais si le comportement surface/encre diffère. |
| **Patches locaux** | Grilles de nœuds de taille limitée. | Bien pour le local ; sous-représente structures continues et cohérence globale. |
| **Version cleaned** | Sur `dl.ash2txt.org/.../ATLAS-15k_surfaces_cleaned/` (3 déc. 2026). ~7,8 % de nœuds valides en moins (`cut` + `smooth`). Masques strictement 0/255 (audit GLM : 0 valeur 1–254 sur 3,92 M pixels). | Ne reflète plus forcément les writers bruts. Conclusions sur la sémantique des masques (#2482) limitées. |
| **Résolutions mixtes** | 8,64 µm et ~9,36 µm. | Artefacts liés à la résolution possibles. |
| **Zones prize** | Champ `3DINK_PRIZE_ALLOWED` : 1 810 patches dans des régions réservées. | Risque de fuite de données de test si non filtré. |
| **Traçage communautaire** | Surfaces Qualzz20, pas nécessairement les segments officiels VC3D. | Qualité variable ; pas de labels d’encre inclus. |

### Recommandations ATLAS-15k

- Stratifier systématiquement par papyrus (et résolution).
- Distinguer version originale Hugging Face vs version cleaned.
- Pour toute analyse de masques : documenter le biais cleaned ou échantillonner la version non nettoyée.
- Ne pas traiter ATLAS-15k comme proxy représentatif de l’ensemble des surfaces Herculaneum.

---

## 2. Datasets Vesuvius Challenge (vue d’ensemble)

### 2.1 Sélection et représentativité

- **Objets scannés** : sous-ensemble des scrolls/fragments (accessibilité, « beaux » exemplaires, utilité pour les prix). Des centaines restent non scannés.
- **Fragments vs scrolls intacts** : fragments = ground truth fort (IR + photos) ; scrolls = labels faibles (pseudo-labels itératifs). **Domain shift** majeur documenté dès 2023.
- **Déséquilibre inter-papyrus** : même logique que ATLAS-15k à l’échelle du corpus officiel.
- **Recto dominant** dans les surfaces tracées et labellisées.

### 2.2 Physique et acquisition

- Carbonisation, couches collées, *sheet switching*, folds, zones densément compressées (diffusion du faisceau).
- Résolutions hétérogènes (~1,1 µm à ~9–10 µm).
- Protocoles variables (keV, facilities DLS/ESRF, masquages, artefacts CT : beam hardening, rings, streaks).
- Certaines régions déjà dégradées à la sortie du scanner → signal irrécupérable en aval.

### 2.3 Labellisation (ink labels) — biais critique

- **Pas de ground truth absolu** sur les scrolls intacts. Labels manuels (conservateurs) puis itératifs (modèle → inspection → nouveaux labels).
- **Déséquilibre de classes** : encre rare (souvent < 5–20 % des pixels). Sampling mal calibré → modèles trop conservateurs ou trop « lumineux ».
- Labels approximatifs : contours orientés forme de lettre, régions *ignore* / supervision masks, renforcement possible d’erreurs de pseudo-labels.
- Biais de profondeur possible (labels 3D / multi-couches vs surface réelle).
- Risque d’hallucination de formes de lettres si fenêtres trop grandes (recommandation Challenge : fenêtres petites).

### 2.4 Segmentation / surface tracing

- Surfaces imparfaites (VC3D, community, ATLAS).
- Erreurs fréquentes de *sheet switching*.
- Qualité des labels de surface reconnue comme goulot (Open Problems 2026).
- Versions cleaned → binarisation et reconstruction.

### 2.5 Compétitions et publication

- Régions réservées aux prix (ex. 3D Ink Detection).
- Publication progressive → distributions d’entraînement changeantes dans le temps.
- Focus sur zones déjà partiellement lisibles → sous-estimation de la difficulté des régions dures.

---

## 3. Impacts pratiques

| Usage | Biais dominant à surveiller |
|-------|-----------------------------|
| Entraînement détection d’encre | Domain shift fragments → scrolls ; déséquilibre de classes ; labels faibles |
| Évaluation de méthodes | Sur-représentation de quelques papyrus ; régions « faciles » |
| Généralisation nouveaux scrolls | Sélection des objets scannés ; hétérogénéité d’acquisition |
| Analyse masques / surfaces | Versions cleaned ; erreurs de tracing |

---

## 4. Recommandations générales HERCULANEUM

1. **Stratifier** par papyrus, résolution et type (fragment vs scroll).
2. Documenter l’origine des labels (manuel / pseudo / cleaned).
3. Utiliser supervision masks et régions de validation tenues hors entraînement.
4. Tester systématiquement le transfert fragments → scrolls et inter-scrolls.
5. Traiter les labels d’encre comme **labels faibles** (weak supervision), pas comme vérité terrain absolue.
6. Pour #2482 et audits de masques : privilégier échantillons non cleaned ou documenter explicitement la limite.

---

## 5. Références

- ATLAS-15k : [Qualzz20/ATLAS-15k](https://huggingface.co/datasets/Qualzz20/ATLAS-15k)
- Version cleaned : `https://dl.ash2txt.org/datasets/surfaces/ATLAS-15k_surfaces_cleaned/`
- Audit GLM (masques) : branche `glm/p1p2-real-data-audit`, `upstream/2482/real-data/INVENTORY.md`
- Issue upstream : [ScrollPrize/villa#2482](https://github.com/ScrollPrize/villa/issues/2482)
- Open Problems / Data : [scrollprize.org](https://scrollprize.org/)

*Document généré pour usage interne. Aucune fusion ni expérience réexécutée dans le cadre de cette analyse.*
