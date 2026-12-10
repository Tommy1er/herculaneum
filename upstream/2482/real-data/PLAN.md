# Prochain correctif — validation sur données réelles (suite de villa #2482)

*Plan HERCULANUM, rédigé le 9 décembre 2026. Fait suite à [`upstream/2482/NOTES.md`](../NOTES.md) et au commentaire publié sur [villa #2482](https://github.com/ScrollPrize/villa/issues/2482) le 8 déc.*

## Contexte (mise à jour du 9 déc.)

- Notre commentaire d'observation est **publié** sur [villa #2482](https://github.com/ScrollPrize/villa/issues/2482) le 8 déc. (Tommy1er) : divergence lecteur-contre-lecteur sur les valeurs de masque 1..254, reproduction publique dans [`upstream/2482/`](../) (script `repro.py`, CI `repro-2482.yml`, résultats JSON). Aucune réponse des mainteneurs à ce jour.
- **Nouveau (9 déc.)** : la PR [villa #2703](https://github.com/ScrollPrize/villa/pull/2703) (EconLearn, doc-only) a été **fermée automatiquement par le bot stale** (14 jours d'inactivité), sans fusion. Conséquence : la doc `tifxyz_format.md` dit toujours « < 255 invalide » alors que `vc_reader` garde 1..254 valides — l'écart doc ↔ code redevient sans correctif en cours.
- Périmètre inchangé : nos preuves sont **synthétiques** ; nous ne revendiquons **aucun impact sur les données réelles** tant que les phases P2–P3 n'ont pas tranché.

## Objectif

Déterminer par l'expérience si la divergence est observable sur des données réelles, et garder un correctif de code prêt à proposer dès que les mainteneurs auront tranché la règle voulue (« 0 invalide » ou « < 255 invalide »).

## Phases

| # | Phase | Contenu | Porteur | Sortie |
|---|---|---|---|---|
| P0 | Veille | Surveiller #2482 (réponses mainteneurs) et #2703 (réouverture éventuelle) ; réagir sous 48 h | Claude (relecture publique) + Directeur (publication) | — |
| P1 | Inventaire | Trouver une portion réelle accessible (segment de surface / volume publié) compatible 12 Go RAM ; lister les `mask.tif` réellement présents | GLM + Antigravity | `real-data/INVENTORY.md` |
| P2 | Audit des masques | Histogramme des valeurs par masque réel — script prêt : [`audit_mask.py`](audit_mask.py) (numpy + tifffile, sans GPU, sans vc_reader) | GLM | `audit.json` + run CI |
| P3 | Contre-lecture | Si valeurs intermédiaires trouvées : exécuter les deux lecteurs sur la même surface réelle, compter les sommets en désaccord + bbox du désaccord | GLM (calcul) + Claude (rédaction) | résultats JSON + projet de commentaire |
| P4 | Correctif prêt | Branche `fix/mask-rule-alignment` : unifier `validityFromMask` (vc_object_store) et `applyMask` (vc_reader) + tests + docs. **Aucune PR ouverte sans arbitrage des mainteneurs** (décision du 26 nov.) | GLM + Claude | branche prête, jamais publiée prématurément |
| P5 | Voie doc | #2703 fermée par le bot : proposer la réouverture (projet 1 ci-dessous) ; sinon après 7 jours sans réaction, PR doc en créditant EconLearn — **accord explicite du Directeur requis** | Directeur | décision datée |

## Critères de sortie

- P2 terminé ⇒ réponse factuelle à « la divergence est-elle observable sur données réelles ? » (oui/non, preuves archivées dans ce dossier).
- Dans les deux cas (oui ou non), publier le constat sur #2482 (projet 2 ci-dessous) : un constat négatif honnête renforce la crédibilité de la première contribution.
- Critère de succès ⑤ « contribution publiée » : **atteint le 8 déc.** — le présent plan couvre le critère ⑥ « prochain correctif sur données réelles défini ».

## Projets de commentaires (à valider par le Directeur avant toute publication)

**Projet 1 — commentaire court sur villa #2703 (encourager la réouverture) :**

> Sorry to see this closed by the stale bot — the doc change is still needed: `vc_reader` keeps values 1..254 valid while `tifxyz_format.md` still says "< 255 invalidates" (numbers in #2482). Hope you can reopen it; happy to test the updated doc against a real segment once merged.

**Projet 2 — commentaire de suivi sur villa #2482 (cas « aucune valeur intermédiaire », à adapter aux résultats de P2) :**

> Follow-up on real data: we audited the `mask.tif` files present in [dataset/segment] ([N] files, [details]): all values are 0/255, no intermediate values observed. So we still have no evidence that the reader-vs-reader divergence affects published data today — consistent with the scope note in our previous comment. Keeping the question open for any writer that emits intermediate values.

## Contraintes matérielles et rôles

- Directeur : Lenovo Ryzen 3 / 12 Go → P1–P2 compatibles (masques = fichiers tif modestes) ; P3 sur un **petit segment** uniquement, sinon déléguer à GLM/Antigravity.
- ChatGPT : contre-vérification du verdict P2 et des sources citées avant publication.
- Qwen : sans dépendance critique sur ce plan.

## Références

- [`upstream/2482/NOTES.md`](../NOTES.md) — reproduction, sources citées, historique des décisions
- [`upstream/2482/real-data/audit_mask.py`](audit_mask.py) — audit des valeurs de masque réelles (P2)
- [villa #2482](https://github.com/ScrollPrize/villa/issues/2482) — issue officielle (ouverte, notre commentaire du 8 déc.)
- [villa #2703](https://github.com/ScrollPrize/villa/pull/2703) — PR doc d'EconLearn, fermée par le bot stale le 9 déc., non fusionnée
- Runs CI : [`repro-2482.yml` run 45866382414](https://github.com/Tommy1er/herculaneum/actions/runs/45866382414) · [run 45170426160](https://github.com/Tommy1er/herculaneum/actions/runs/45170426160)
