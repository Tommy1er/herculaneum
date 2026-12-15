# T36 — H003 cycle 1, avis scientifique du 15 décembre 2026

**Arrêter cette configuration de G1. Conserver B1 comme comparateur pour F1 sur données neuves.** Avis soumis au directeur. Sur les six régions des deux papyri, le F0,5 moyen vaut 0,3574 pour B1, 0,3149 pour tout-encre et 0,2959 pour G1. La règle de poursuite de la [grille antérieure](https://github.com/Tommy1er/herculaneum/blob/bed0b99d/experiments/H003-cycle1/T36-verdict.md) échoue. Les deux bornes hautes du contraste principal sont négatives.

## Recalcul sur les sorties archivées

[PR #78, données de calcul à 2633a68d](https://github.com/Tommy1er/herculaneum/tree/2633a68d3cd19b730d78bea05d73b47dddbc6020/experiments/H003-cycle1/results) · [gel #76](https://github.com/Tommy1er/herculaneum/pull/76) · [T22 #61](https://github.com/Tommy1er/herculaneum/pull/61).

| Contraste | ΔF0,5 | IC 95 % à 128 px | IC 95 % à 256 px |
|---|---:|---|---|
| G1 − B1 | −0,06151 | [−0,08254 à −0,04031] | [−0,09298 à −0,02968] |
| G1 − tout-encre | −0,01895 | [−0,02492 à −0,01358] | [−0,02923 à −0,01035] |
| B1 − tout-encre | +0,04256 | [+0,02358 à +0,06144] | [+0,01417 à +0,06974] |

Sur 5 555 270 pixels supervisés, 1 469 632 portent de l’encre (26,45 %). Les 364 et 92 blocs sont rééchantillonnés par région. Les comptes sont additionnés par papyrus puis les deux écarts sont moyennés à poids égaux.

| Zone | Pixels | Prévalence | Blocs 128 / 256 | B1 | G1 | Tout-encre | G1 − B1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| P4-R1 | 986928 | 0,3287 | 64 / 16 | 0,4265 | 0,3574 | 0,3797 | -0,0691 |
| P4-R2 | 1048576 | 0,1043 | 64 / 16 | 0,1913 | 0,1187 | 0,1271 | -0,0727 |
| P4-R3 | 993216 | 0,2169 | 64 / 16 | 0,3154 | 0,2492 | 0,2571 | -0,0662 |
| P1667-R1 | 1021545 | 0,3956 | 64 / 16 | 0,4643 | 0,4124 | 0,4499 | -0,0519 |
| P1667-R2 | 698146 | 0,4043 | 52 / 14 | 0,4092 | 0,4255 | 0,4589 | 0,0162 |
| P1667-R3 | 806859 | 0,1662 | 56 / 14 | 0,2682 | 0,1879 | 0,1995 | -0,0803 |
| PHerc1667 | 2526550 | 0,3247 | 172 / 44 | 0,3984 | 0,3483 | 0,3754 | -0,0500 |
| PHercParis4 | 3028720 | 0,2143 | 192 / 48 | 0,3165 | 0,2435 | 0,2543 | -0,0730 |

G1 devance B1 uniquement sur P1667-R2, où tout-encre devance les deux. Cette inversion régionale ne motive aucune exclusion. B1 dépasse tout-encre en moyenne et sur chacun des deux papyri. Le contraste B1 contre tout-encre reste descriptif. Les polarités et fenêtres sélectionnées diffèrent entre les chaînes. La résolution native est liée au papyrus. Impossible d’attribuer l’écart au seul mécanisme de normalisation ou d’extrapoler à toute la famille G1.

## Portée et conformité

- Gel déclaré sur `8633ae0`, calcul sur `529a6ea`. Empreinte canonique recalculée `e102bb3ff20a8238c247a5096420f652e6f3192a5ff370634deb272008dca22c`. Le fichier frozen.json est identique à celui de main au contrôle. Les six empreintes déclarées des archives complètes concordent avec le gel.
- Le certificat fourni t34-1.1 indique 207 contrôles réussis sur 207. La vérification ci-dessous contrôle son contenu et reproduit les scores et six intervalles à 10⁻¹² près. Aucun NPZ ouvert, aucune nouvelle prédiction, aucune réexécution du certificat sur les scans.
- Chronologie UTC du 15 décembre. #76 fusionnée à 11 h 02, [GO rapporté](https://github.com/Tommy1er/herculaneum/pull/76#issuecomment-7732651673), #78 ouverte avec résultats à 11 h 16, #77 fusionnée à 11 h 21, #61 à 11 h 51. Le correctif de contrôle avant masquage #77 est donc ultérieur au calcul. Le gel fixe les paramètres mais la fusion finale de T22 ne peut être présentée comme antérieure aux résultats. L’unicité de la passe repose sur le journal opérateur. [Adam a consigné](https://github.com/Tommy1er/herculaneum/pull/78#issuecomment-7733928288) une exécution antérieure au GO de 11 h 45. La séquence prévue n’a donc pas été respectée selon ce relevé. L’heure de lancement rapportée (11 h 17) est elle-même postérieure à l’ouverture de la PR contenant les résultats (11 h 16 min 20 s). Le commentaire de 11 h 02 évoque un accord antérieur. Faute de journal horodaté permettant de résoudre ces divergences, l’autorisation préalable distincte reste non établie. Pour le cycle 2, consigner le GO daté et l’empreinte du gel avant la commande, puis l’heure de démarrage. Conserver les sorties originales sans rejeu.
- Lecture descriptive conditionnelle. La puissance projetée pour détecter +0,02 était limitée. Le désavantage observé reste cohérent aux deux échelles. Ne pas convertir cette analyse en validation confirmatoire rétroactive.

## Suite proposée

T32 (#72) sur régions inédites. Priorité documentaire à M2 LOSO0139, sous réserve de T28 pour deux papyri et du benchmark T35 sur réglage seul. Aucun poids retenu définitivement. Le benchmark exploratoire M3 sur PHerc. 1667 (#83) ne rend pas cette région admissible pour un nouveau test. Le test H003 est consommé. Garder toute optimisation ultérieure sur données neuves.

Bilan Villa vérifié le 15 décembre. [PR #2952](https://github.com/ScrollPrize/villa/pull/2952) ouverte, en attente de décision. Les issues [#2482](https://github.com/ScrollPrize/villa/issues/2482) et [#2923](https://github.com/ScrollPrize/villa/issues/2923) restent ouvertes. Aucune fusion amont revendiquée.

## Annexe des comptes

Précision de tout-pas-encre indéfinie, valeur conventionnelle zéro du moteur. F1 désigne ici la métrique.

| Zone | Méthode | TP | FP | FN | TN | Précision | Rappel | F1 | F0,5 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| P4-R1 | all_no_ink | 0 | 0 | 324410 | 662518 | 0,0000 | 0,0000 | 0,0000 | 0,0000 |
| P4-R1 | all_ink | 324410 | 662518 | 0 | 0 | 0,3287 | 1,0000 | 0,4948 | 0,3797 |
| P4-R1 | B1 | 256743 | 414687 | 67667 | 247831 | 0,3824 | 0,7914 | 0,5156 | 0,4265 |
| P4-R1 | G1 | 172273 | 349227 | 152137 | 313291 | 0,3303 | 0,5310 | 0,4073 | 0,3574 |
| P4-R2 | all_no_ink | 0 | 0 | 109376 | 939200 | 0,0000 | 0,0000 | 0,0000 | 0,0000 |
| P4-R2 | all_ink | 109376 | 939200 | 0 | 0 | 0,1043 | 1,0000 | 0,1889 | 0,1271 |
| P4-R2 | B1 | 100673 | 529731 | 8703 | 409469 | 0,1597 | 0,9204 | 0,2722 | 0,1913 |
| P4-R2 | G1 | 54708 | 494245 | 54668 | 444955 | 0,0997 | 0,5002 | 0,1662 | 0,1187 |
| P4-R3 | all_no_ink | 0 | 0 | 215400 | 777816 | 0,0000 | 0,0000 | 0,0000 | 0,0000 |
| P4-R3 | all_ink | 215400 | 777816 | 0 | 0 | 0,2169 | 1,0000 | 0,3564 | 0,2571 |
| P4-R3 | B1 | 115264 | 287634 | 100136 | 490182 | 0,2861 | 0,5351 | 0,3728 | 0,3154 |
| P4-R3 | G1 | 116162 | 412653 | 99238 | 365163 | 0,2197 | 0,5393 | 0,3122 | 0,2492 |
| P1667-R1 | all_no_ink | 0 | 0 | 404074 | 617471 | 0,0000 | 0,0000 | 0,0000 | 0,0000 |
| P1667-R1 | all_ink | 404074 | 617471 | 0 | 0 | 0,3956 | 1,0000 | 0,5669 | 0,4499 |
| P1667-R1 | B1 | 374614 | 532824 | 29460 | 84647 | 0,4128 | 0,9271 | 0,5713 | 0,4643 |
| P1667-R1 | G1 | 209463 | 324344 | 194611 | 293127 | 0,3924 | 0,5184 | 0,4467 | 0,4124 |
| P1667-R2 | all_no_ink | 0 | 0 | 282235 | 415911 | 0,0000 | 0,0000 | 0,0000 | 0,0000 |
| P1667-R2 | all_ink | 282235 | 415911 | 0 | 0 | 0,4043 | 1,0000 | 0,5758 | 0,4589 |
| P1667-R2 | B1 | 196380 | 332905 | 85855 | 83006 | 0,3710 | 0,6958 | 0,4840 | 0,4092 |
| P1667-R2 | G1 | 151133 | 222332 | 131102 | 193579 | 0,4047 | 0,5355 | 0,4610 | 0,4255 |
| P1667-R3 | all_no_ink | 0 | 0 | 134137 | 672722 | 0,0000 | 0,0000 | 0,0000 | 0,0000 |
| P1667-R3 | all_ink | 134137 | 672722 | 0 | 0 | 0,1662 | 1,0000 | 0,2851 | 0,1995 |
| P1667-R3 | B1 | 120408 | 407160 | 13729 | 265562 | 0,2282 | 0,8976 | 0,3639 | 0,2682 |
| P1667-R3 | G1 | 70207 | 363315 | 63930 | 309407 | 0,1619 | 0,5234 | 0,2474 | 0,1879 |
| PHerc1667 | all_no_ink | 0 | 0 | 820446 | 1706104 | 0,0000 | 0,0000 | 0,0000 | 0,0000 |
| PHerc1667 | all_ink | 820446 | 1706104 | 0 | 0 | 0,3247 | 1,0000 | 0,4903 | 0,3754 |
| PHerc1667 | B1 | 691402 | 1272889 | 129044 | 433215 | 0,3520 | 0,8427 | 0,4966 | 0,3984 |
| PHerc1667 | G1 | 430803 | 909991 | 389643 | 796113 | 0,3213 | 0,5251 | 0,3987 | 0,3483 |
| PHercParis4 | all_no_ink | 0 | 0 | 649186 | 2379534 | 0,0000 | 0,0000 | 0,0000 | 0,0000 |
| PHercParis4 | all_ink | 649186 | 2379534 | 0 | 0 | 0,2143 | 1,0000 | 0,3530 | 0,2543 |
| PHercParis4 | B1 | 472680 | 1232052 | 176506 | 1147482 | 0,2773 | 0,7281 | 0,4016 | 0,3165 |
| PHercParis4 | G1 | 343143 | 1256125 | 306043 | 1123409 | 0,2146 | 0,5286 | 0,3052 | 0,2435 |

## Reproduction sur les quatre JSON archivés

Depuis le dossier results de la révision #78 indiquée, Python 3.12, NumPy 2.3.5, assertions activées. Les trois contrastes partagent les mêmes tirages appariés à chaque taille.

```bash
python - <<'PY'
import json, hashlib
from pathlib import Path
import numpy as np

f,s,u,a = [json.loads(Path(x+'.json').read_text()) for x in
           ('frozen','scores','uncertainty','audit-t34-report')]
h = hashlib.sha256(json.dumps(f, sort_keys=True, separators=(',',':')).encode()).hexdigest()
assert h == s['frozen_sha256'] == u['frozen_sha256'] == a['frozen_sha256_recomputed']
assert a['certificate'] and len(a['checks']) == 207 and all(c['ok'] for c in a['checks'])
assert s['data_sha256'] == {r['region_id']:r['data_sha256'] for r in f['regions']}
assert u['plan'] == f['config']['uncertainty']
methods = ['glm_norm_contrast','B1','all_ink','all_no_ink']
cols = ['tp','fp','fn','tn']
assert s['block_counts']['columns'] == cols
rows = s['block_counts']['regions']
reg = {x['region_id']:x['scores'] for x in s['by_region']}
assert len(rows) == len(reg) == 6
def score(v):
    tp,fp,fn,tn = np.moveaxis(v,-1,0)
    den = 5*tp+4*fp+fn
    return np.divide(5*tp,den,out=np.zeros_like(den,float),where=den>0)
def check(v,tab):
    assert v.tolist() == [[tab[m][c] for c in cols] for m in methods]
    np.testing.assert_allclose(score(v),[tab[m]['f05'] for m in methods],rtol=0,atol=1e-12)
for k in (1,2):
    mat, pap = {}, {}
    for r in rows:
        name,p = r['region_id'],r['papyrus_id']
        v = np.stack([r['counts'][m] for m in methods],axis=1)
        assert v.dtype.kind in 'iu' and (v>=0).all()
        assert not np.ptp(v.sum(2),axis=1).any()
        assert not np.ptp(v[:,:,0]+v[:,:,2],axis=1).any()
        check(v.sum(0),reg[name])
        pap[p] = pap.get(p,0)+v.sum(0)
        xy = np.array(r['tiles_yxyx'])[:,:2]//(128*k)
        keys, idx = np.unique(xy,axis=0,return_inverse=True)
        b = np.zeros((len(keys),4,4),dtype=np.int64)
        np.add.at(b,idx.ravel(),v)
        mat[name] = b
    for p in pap:
        check(pap[p],s['by_papyrus'][p])
    mean = np.mean([score(v) for v in pap.values()],0)
    rng = np.random.default_rng(20261215)
    draws = {p:np.zeros((10000,4,4),dtype=np.int64) for p in pap}
    for i in range(10000):
        for r in rows:
            b = mat[r['region_id']]
            draws[r['papyrus_id']][i] += b[rng.integers(len(b),size=len(b))].sum(0)
    sim = np.mean([score(v) for v in draws.values()],0)
    for t in u['analyses']:
        if t['block_tiles'] != k:
            continue
        assert t['n_blocks'] == {n:len(v) for n,v in mat.items()}
        j,l = [methods.index(t[x]) for x in ('candidate','reference')]
        result = [mean[j]-mean[l],*np.percentile(sim[:,j]-sim[:,l],[2.5,97.5])]
        np.testing.assert_allclose(result,[t['delta_f05'],*t['percentile_95']],rtol=0,atol=1e-12)
        print(128*k,j,l,np.round(result,7))
PY
```
