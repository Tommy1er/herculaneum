# Décisions

Format : date — décision — raison. Trois lignes maximum par décision.

- **2026-11-23** — Aucun achat de matériel ; calcul local sur CPU, GPU via Colab/Kaggle si nécessaire. — Budget 0 DH ; 12 Go de RAM suffisent pour travailler par petits blocs.
- **2026-11-23** — Deux voies : A (expériences, d'abord pour apprendre) et B (corrections du dépôt `villa`, prioritaire dès qu'une issue adaptée est trouvée). — La voie B est faisable sans GPU et récompensée chaque mois.
- **2026-11-23** — Pas de gouvernance de comité : une tâche = un livrable vérifiable, relu par une autre IA, fusionné par Abdoulaye. — Éviter que l'organisation prenne le pas sur le travail.
- **2026-11-23** — Issue villa #2458 exclue : la PR #2463 la corrige, avec tests, et a été vérifiée par un autre contributeur (constat ChatGPT). — Éviter le travail en double.
- **2026-11-23** — Première piste voie B : #2482 (traitement des masques). On commence par une reproduction, pas par une correction, tant que le comportement attendu n'est pas confirmé. — Ne pas corriger dans la mauvaise direction.
- **2026-12-08** — Abdoulaye décide des fusions ; Claude exécute la fusion des PR qu'il a approuvées, CI verte (#8, #9). — Gagner du temps sans retirer la décision au directeur.
- **2026-12-08** — Le directeur intègre Antigravity à l'équipe comme ingénieur senior. — Priorité à la reproductibilité, aux données réelles, à l'intégration technique et aux contributions amont ; indépendance des revues et autorité de fusion inchangées.
- **2026-12-19** — Cycle 2 : étiquettes fixées en `_v2`, sans regarder aucun score ; MAN5 et les fragments étiquetés d'après photo forment un volet séparé et exploratoire, sans remplacer 0009B/0841/0500P2 ; l'annotation humaine à l'aveugle est reportée. — Choix délégué à Claude par Abdoulaye sous son GO permanent (19/12, 20:35 UTC) ; détail dans `experiments/H003-cycle2/T28-alternative-et-protocole.md`.
- **2026-12-19** — Tout gel confirmatoire porte `"go_lock": "required"` ; les évaluations exploratoires et historiques ne passent pas toutes par le verrou. — Depuis #102, seul un gel lié au verrou refuse un scoring hors `go_lock.run_once` ; exiger le verrou partout casserait les évaluations existantes (#104).
- **2026-12-22** — Benchmark photo (T37) : Frag4 en premier pour l'admissibilité seulement, aucun fragment admis pour un score ; recherche de photo brute de Frag5–6 close ; travail réel sur MAN5 reporté. — Décision ChatGPT sur #111 (7945726450) : ni la date du poids M3 (12/12/2024) ni des dimensions concordantes ne prouvent l'indépendance ou l'alignement ; détail dans `experiments/T37-benchmark-photo/README.md` §8.
