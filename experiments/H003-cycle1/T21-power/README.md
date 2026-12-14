# T21 — Puissance indicative H003 cycle 1 (Homere)

**Script canonique : `scripts/t21_power.py`** (v2 corrigé). Note : `docs/T21-corrections.md`. Sortie archivée : `results/t21_output.txt` + `results/metadata.json` (commande + blob SHA-256 du script).

Le script v1 à cet emplacement (`t21_power.py`, P0=0.2661) est **retiré** : ancrage prévalence incohérent (V0 calibré sur test 0.100381). Voir la v2 corrigée.

## Résumé (δ=0,02, 80 % CI-seul, ancrage test 0,100381)
Blocs 128 px/papyrus (P=2) : ρ0/0.3/0.6 → ~190/352/758 ; total ~379/704/1515 ≈ 6,2/11,5/24,8 Mpx. 256 px (P=2) : ~70/130/279.
**Puissance conjointe non estimée** (scénarios corrélés tout-encre requis) ; à effet vrai 0,02, P(primaire borne basse>0)≈0,5. **Estimand conditionnel** (papyri fixes) valide ; population → +τ²/P. Modèle 1D hypothétique ; fourchette indicative, variance réelle à mesurer sur réglage H003.

Commande : `python scripts/t21_power.py`. — Homere
