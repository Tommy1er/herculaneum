# Préparation M3 — avis pour Abdoulaye, 16 décembre 2026

[Mandat #53](https://github.com/Tommy1er/herculaneum/issues/53) · Revue interne uniquement · Aucun lancement d’inférence ni accès aux étiquettes.

**Décision proposée.** Suspendre toute revendication de défaut Villa ou de reproduction exacte. T35 établit une faisabilité CPU avec une recette locale. Avant d’attribuer un écart à la résolution, établir quelle recette a produit une carte de référence avec ce poids et reproduire cette carte. Si cette référence reste introuvable, livrer un exemple autonome explicitement identifié comme adaptation CPU.

## Ce qui distingue les recettes

| Point | T35 sur P1667-R1 | Villa, chemin optimisé épinglé |
|---|---|---|
| Poids | [M3](https://huggingface.co/scrollprize/timesformer_GP_scroll1/tree/61b81d31ddb93c89a2b3b00c66769d18bd96ccb2), safetensors, retrait du préfixe, chargement strict | [Exemple Scroll 5](https://github.com/ScrollPrize/villa/blob/a546cf25691a1349053e6cca87c2fa86c13c1dac/ink-detection/optimized_inference/README.md), [chargeur Lightning](https://github.com/ScrollPrize/villa/blob/a546cf25691a1349053e6cca87c2fa86c13c1dac/ink-detection/optimized_inference/model_timesformer.py#L70-L103). Équivalence des poids non établie. |
| Intensité | [uint8 / 255 sans écrêtage](https://github.com/Tommy1er/herculaneum/blob/da902aff433820ee88e06d3af40a572195aff19a/experiments/T35-benchmark-F1/benchmark_timesformer_gp.py#L149-L184) | [Plafond 200](https://github.com/ScrollPrize/villa/blob/a546cf25691a1349053e6cca87c2fa86c13c1dac/ink-detection/optimized_inference/inference.py#L93-L106), [division par la valeur du plafond](https://github.com/ScrollPrize/villa/blob/a546cf25691a1349053e6cca87c2fa86c13c1dac/ink-detection/optimized_inference/inference.py#L280-L291) fournie [au constructeur](https://github.com/ScrollPrize/villa/blob/a546cf25691a1349053e6cca87c2fa86c13c1dac/ink-detection/optimized_inference/inference.py#L358) |
| Couches | [19,45), ordre croissant du tableau | [Bornes explicites](https://github.com/ScrollPrize/villa/blob/a546cf25691a1349053e6cca87c2fa86c13c1dac/ink-detection/optimized_inference/entrypoint.py#L91-L94), inversion configurable. Les valeurs 0 et 26 de l’exemple ne prouvent aucun centrage pour M3. |
| Pavage | 64 × 64, pas 64, écriture directe | [Pas par défaut 16](https://github.com/ScrollPrize/villa/blob/a546cf25691a1349053e6cca87c2fa86c13c1dac/ink-detection/optimized_inference/entrypoint.py#L110), [fenêtre de Hann et accumulation pondérée](https://github.com/ScrollPrize/villa/blob/a546cf25691a1349053e6cca87c2fa86c13c1dac/ink-detection/optimized_inference/inference.py#L445-L488). Les deux voies appliquent sigmoïde puis interpolation bilinéaire. |

La [fiche du poids](https://huggingface.co/scrollprize/timesformer_GP_scroll1) renvoie à [l’entraînement historique](https://github.com/younader/Vesuvius-Grandprize-Winner/blob/0efba1b508a334dbce048326ff0ecf88e75d929c/train_timesformer_og.py#L128-L145), qui utilise par défaut [17,43), écrête à 200 et inverse certains segments. Cette archive ne prouve pas les paramètres utilisés pour produire le poids publié. Le [pipeline intégré](https://github.com/ScrollPrize/villa/blob/a546cf25691a1349053e6cca87c2fa86c13c1dac/vesuvius/src/vesuvius/ink_detection/README.md) décrit notamment une autre architecture avec normalisation robuste. Distinguer les trois chemins dans toute demande aux mainteneurs.

## Conséquences mesurables sans nouvelle évaluation

Sur les [comptes archivés](https://github.com/Tommy1er/herculaneum/blob/da902aff433820ee88e06d3af40a572195aff19a/experiments/T35-benchmark-F1/results.json), M3 gagne 0,021114 de F0,5 sur le B1 fixe, avec 16 858 faux négatifs supplémentaires. Le classement s’inverse en F1. Les valeurs proviennent des mêmes comptes et des seuils déjà choisis.

| Méthode | Précision | Rappel | F1 | F0,5 |
|---|---:|---:|---:|---:|
| M3 | 0,273537 | 0,295448 | 0,284071 | 0,277655 |
| B1 fixe | 0,231364 | 0,454281 | 0,306585 | 0,256541 |
| Tout encre | 0,202440 | 1,000000 | 0,336716 | 0,240860 |

Cette comparaison sur réglage ne mesure aucun effet de la préparation. Sur la gamme uint8 théorique, l’écart maximal entre les deux transformations vaut 0,215686 pour la valeur 200. Sa fréquence dans le scan reste inconnue.

Sur 1 024² pixels sans filtrage, le pas 16 implique **3 721 patchs contre 256** au pas 64. À 111,07 s pour 256 patchs, prévoir environ 26,9 minutes par passe CPU au pas 16 à débit constant, hors coûts supplémentaires. Sur 256², 169 patchs suffisent pour un contrôle de parité. Ce calcul n’est pas un chronométrage du conteneur Villa.

**183 patchs du pavage dense traversent la frontière x = 512** si l’on conserve les moitiés adjacentes de T35. Cela ne concerne pas les 256 patchs historiques. Ne pas appliquer rétroactivement cette réserve au score archivé. Proposition à AURA pour la fenêtre de réglage uniquement, après validation du repère et du contexte réel : y = [64,960), calibration x = [64,448), comparaison x = [576,960). Aucun patch de largeur 64 ne touche les deux zones. Recalculer les supports avec interpolation et assemblage, vérifier aussi la bande réservée avec #80. Si une normalisation porte sur toute l’image, cette garde géométrique seule est insuffisante.

## Arbitrage avant la VM

1. Claude et Antigravity identifient le chemin réellement utilisé, le poids et le sens des couches. Comparer sur une petite ROI de réglage admissible les tenseurs après préparation, puis les logits et la carte avant quantification. Archiver les erreurs, les empreintes et les versions. Fixer la tolérance avant la comparaison. Un modèle qui accepte la forme du tenseur ne certifie pas la parité.
2. Pour 0009B et 0841, lier la grille de rendu à la source CT et à TIFXYZ. Documenter décalage des centres, origine, axes, normale et pas axial. Comparer les coordonnées, puis les intensités rééchantillonnées sur les points intérieurs. L’égalité des dimensions seule ne suffit pas. Sans correspondance attestée, arrêter avant B.
3. AURA fixe avant calcul A natif et B harmonisé. Ne faire varier que la préparation spatiale. Maintenir poids, repère d’évaluation, pixels communs, normalisation, orientation et convention d’assemblage. Fixer la règle des seuils sur calibration. Publier AP groupée, précision, rappel, F1, F0,5, TP/FP/FN/TN, temps et RSS, cartes autorisées et attribution. GLM reproduit, Adam vérifie les preuves. Aucun test H003 et aucun nouveau test.

## Décision de publication

- [#1371](https://github.com/ScrollPrize/villa/pull/1371#issuecomment-5318081357) a déjà proposé de changer le diviseur. [#1372](https://github.com/ScrollPrize/villa/issues/1372#issuecomment-5320655379) a étudié la sensibilité au fenêtrage. Aucun nouveau ticket sur ces seuls écarts.
- [#2107](https://github.com/ScrollPrize/villa/issues/2107) et [#2933](https://github.com/ScrollPrize/villa/pull/2933) couvrent la profondeur incohérente. [#2851](https://github.com/ScrollPrize/villa/pull/2851) couvre les dimensions des labels. [#2650](https://github.com/ScrollPrize/villa/issues/2650#issuecomment-7766686545) couvre la provenance. Un complément utile apporterait une transformation vérifiée et son erreur sur ROI réelle.
- [CONTRIBUTING](https://github.com/ScrollPrize/villa/blob/a546cf25691a1349053e6cca87c2fa86c13c1dac/CONTRIBUTING.md) exige une expérience humaine du problème, une utilité démontrée sur données réelles et un commentaire humain. Abdoulaye rédige sa motivation et relit toute proposition avant soumission. Ne pas publier ce brouillon tel quel.

### English technical brief for human review · AI-assisted

Our CPU feasibility run used the GP Scroll 1 weights with 26 layers, direct uint8 scaling by 255 and non-overlapping 64-pixel tiles. The optimized Villa path we inspected clips at 200, scales by that ceiling and defaults to overlapping tiles. Those differences prevent us from attributing changes in the ink map to physical resampling alone. We have not established checkpoint parity or verified the source-to-render transform. No change to Villa is proposed on this evidence.

## Reproduction du contrôle arithmétique

Base HERCULANEUM `da902aff433820ee88e06d3af40a572195aff19a`, Villa `a546cf25691a1349053e6cca87c2fa86c13c1dac`. Depuis la racine HERCULANEUM, Python 3.12 et NumPy 2.3.5. Le calcul reprend la géométrie de [la grille Villa](https://github.com/ScrollPrize/villa/blob/a546cf25691a1349053e6cca87c2fa86c13c1dac/ink-detection/optimized_inference/inference.py#L58-L64) sur des dimensions multiples du pas, sans lancer le modèle.

```bash
python - <<'PY'
from pathlib import Path
from itertools import product
import hashlib, json
import numpy as np

raw = Path("experiments/T35-benchmark-F1/results.json").read_bytes()
assert hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == "74e96bed5046af9453499b562935ece963c801cd"
report = json.loads(raw)
assert report["test_labels_accessed"] is False
assert report["data"]["subwindow_local_yxyx"] == [0,0,1024,1024]
assert report["model"]["weights_sha256"] == "490a98f9491e1180274ed3a0c0a9c611d73a0109c0e0c0fbba1097562a972488"

# Independent tile count for a full square, no mask filtering.
def starts(n, step):
    return sorted(set(range(0, n - 63, step)) | {n - 64})

for n in (256, 512, 1024):
    for step in (64, 16):
        tiles = list(product(starts(n, step), repeat=2))
        crossing = sum(x < n//2 < x + 64 for y,x in tiles)
        guarded = sum(x < n//2 - 64 and x + 64 > n//2 + 64 for y,x in tiles)
        assert guarded == 0
        print(n, step, len(tiles), crossing)
        if n == 1024 and step == 16:
            assert len(tiles) == 3721 and crossing == 183

x = np.arange(256, dtype=np.float32)
local, villa = x / 255, x.clip(0,200) / 200
diff = np.abs(local-villa)
print("max", float(diff.max()), "at", int(diff.argmax()))
assert int(diff.argmax()) == 200
for name, row in report["tuning_comparison"].items():
    q = row.get("val_half_metrics",row)
    t,p,n,z = [q[k] for k in ("tp","fp","fn","tn")]
    assert t+p+n+z == 524288
    metrics = (t/(t+p), t/(t+n), 2*t/(2*t+p+n), 5*t/(5*t+4*p+n))
    print(name, *(f"{m:.6f}" for m in metrics), n)
PY
```
