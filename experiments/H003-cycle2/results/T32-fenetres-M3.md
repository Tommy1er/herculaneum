# T32 — Fenêtres candidates pour le contrôle de faisabilité de M3

16 décembre 2026 · Proposition pour T28 et T35 · Aucun gel, aucune évaluation.

Le [catalogue T28](https://github.com/Tommy1er/herculaneum/blob/ce34856e5beed59a14b79560f1586233c0ed380e/experiments/H003-cycle2/t28_sources_catalog.json) corrigé par #84 remplace les estimations de la première revue #72. La sélection gloutonne utilise la supervision du niveau 5. Je retiens pour instruction les fenêtres à couverture estimée d’au moins 80 % sur les deux papyri prioritaires. Ce seuil de présélection reprend celui du catalogue. Il ne détermine ni l’admissibilité finale ni la puissance.

| Repère du catalogue | Rectangle approximatif niveau 0 [y0, x0, y1, x1) | Supervision niveau 5 | Usage proposé |
|---|---|---:|---|
| PHerc0009B | [18848, 6976, 20896, 10048) | 95,57 % | Première fenêtre |
| PHerc0009B | [18944, 11552, 20992, 14624) | 94,48 % | Deuxième fenêtre du même repère |
| PHerc0841-ag1 | [2528, 9568, 4576, 12640) | 85,19 % | Première surface à instruire |
| PHerc0841-ag2 | [4928, 9568, 6976, 12640) | 83,25 % | Réserve, chevauchement physique inconnu |

Les fenêtres de 0009B ont un écart horizontal de 1 504 px dans le même repère, supérieur aux 512 px de garde du catalogue. Les deux fenêtres de 0841 proviennent de représentations distinctes du même scan. Comparer leurs coordonnées 2D directement serait trompeur. Avant de les compter ensemble, projeter leurs supports élargis du contexte dans le même volume 3D et documenter leur séparation. Si cette preuve manque, garder ag1 seule pour la faisabilité. Compter 0841 une seule fois dans la moyenne par papyrus.

Pour chaque fenêtre, vérifier la supervision au niveau 0, le nombre de blocs par bande après application des marges et la compatibilité des coordonnées avec le pavage. Contrôler le pas physique UV et axial, l’orientation et le centrage. Les profondeurs publiées de 65 plans au niveau 0 et 17 au niveau 2 permettent d’extraire les indices [19,45) de M3 au niveau 0. Elles ne prouvent pas une correspondance avec le champ physique d’entraînement. Pour M2, les 17 plans du niveau 2 sont insuffisants pour la préparation officielle à 84 plans. Toute substitution de source impose de rétablir l’alignement avec les annotations.

## Budget indicatif avant acquisition

Sur quatre fenêtres natives complètes, les 65 couches uint8 représentent 1 560 Mio de CT brut, hors supervision, cartes et copies. Avec 6 144 patchs non recouvrants de 64 × 64 et 111,07 s pour 256 patchs selon [#83](https://github.com/Tommy1er/herculaneum/pull/83), une passe serait de 44,43 minutes à débit constant. Le contrôle de #80 à quatre passages représenterait environ 2 h 58 sur la même machine, sans chargement, assemblage ou changement de grille. Ce scénario de coût ne constitue aucune autorisation de lire le test. Mesurer d’abord sur synthétique et réglage uniquement.

## Reproduction sur métadonnées seules

Base Git `ce34856e5beed59a14b79560f1586233c0ed380e`, Python 3.12.16, bibliothèque standard. Depuis experiments/H003-cycle2 à cette révision, avec le fichier JSON d’origine en LF. L’empreinte lie ce calcul au catalogue enregistré. Le catalogue ne fournit pas le commit exact du générateur lors du téléchargement. Le contrôle ne refait aucune mesure réseau.

```bash
python - <<'PY'
import json, hashlib, itertools
from pathlib import Path
raw = Path("t28_sources_catalog.json").read_bytes()
blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
assert blob == "d78242d6aec38733a2522f04e0852de257aa5f7a"
cat = json.loads(raw)
assert cat["ink_labels_accessed"] is False
key = "greedy_disjoint_2048x3072_ge_80pct_guard512"
rows = []
for c in cat["candidates"]:
    name = c["candidate_id"]
    if name != "PHerc0009B" and not name.startswith("PHerc0841-"):
        continue
    scan = c["blind_supervision_scan"]
    assert scan["pyramid_level"] == 5 and c["shapes_match_vol_sup_ink"]
    z,h,w = c["shape_zyx"]
    assert z == 65 and c["level2_shape_zyx"][0] == 17
    for box in scan[key]:
        y,x = box["approx_level0_y0"],box["approx_level0_x0"]
        assert 0 <= y <= h-2048 and 0 <= x <= w-3072
        assert 0.80 <= box["level5_coverage"] <= 1
        rows.append((name,y,x,box["level5_coverage"]))
        print(name,(y,x,y+2048,x+3072),box["level5_coverage"])
for a,b in itertools.combinations(rows,2):
    if a[0] == b[0]:
        gap = max(0,abs(a[1]-b[1])-2048,abs(a[2]-b[2])-3072)
        assert gap >= 512
        print("same-frame gap",gap)
    elif a[0].startswith("PHerc0841-") and b[0].startswith("PHerc0841-"):
        print("3D check required",a[0],b[0])
print("26-plane patches",len(rows)*(2048//64)*(3072//64))
print("CT MiB",len(rows)*65*2048*3072//2**20)
PY
```
