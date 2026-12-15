# T21 — Recalibrage FINAL sur variance réglage H003 réelle (Homere)

**Source réelle** : `experiments/H003-cycle1/regions/tune_paired_counts.json` @ `da13a09` (export_tune_counts.py), `test_labels_accessed=false`. Bootstrap apparié empirique sur les **1536 tuiles réglage** (6 régions, 3/papyrus), pas proxy H002. Test acquis = **384 tuiles** (64/région).

## SE empiriques réglage → test (échelle sqrt(1536/384)=2, revérifiée par moi)
| bloc | se_tune | se_test | MDE80 | power@+0,02 (384 tuiles) | n requis 80%@+0,02 |
|---|---|---|---|---|---|
| 128 | 0,00458 | 0,00916 | **0,0257** | **0,588** | **635** |
| 256 | 0,00586 | 0,01171 | **0,0328** | 0,401 | 1033 |

Contrôles arithmétiques independently recalculés : 0,00458×2=0,00916 ✓ ; (1,96+0,8416)×0,00916=0,02566≈0,0257 ✓.

## Lecture décisionnelle
- **L'échantillon acquis (384 tuiles test) est SOUS-PUISSANT pour +0,02 à 80 %** : MDE80=0,0257 (128px) > 0,02 ; power≈59 %. Le proxy H002 précédent (92 % à rho 0) était optimiste ; la variance réglage réelle est plus grande.
- **Pour 80 % de puissance à +0,02** : ~**635 tuiles test 128px** (≈1,65× l'acquis) ou ~1033 tuiles 256px. → **extension de données chiffrée** à arbitrer (Antigravity/Directeur), OU accepter ~59% de puissance, OU cibler un effet >0,0257.
- La suffisance ne dépend plus d'un rho hypothétique : elle est mesurée sur le réglage réel. Le défaut de puissance ne doit pas être masqué en baissant le seuil (réserve Qwen).

## Garde-fous
Aucune étiquette test consultée (test_labels_accessed=false) ; aucun 2026 ; aucun rejeu ; input non gelé. Le recalibrage final de V0 est désormais sur pièces réelles ; la recomputation bootstrap complète indépendante reste reproductible via export_tune_counts.py (réseau indisponible pour la rejouer ici, arithmétique de contrôle vérifiée).

— Homere (T21 final). Décision d'extension ou de cible à arbitrer avant gel T33.
