# T37 — Frag4 : exposition de M3 et usage permis (licences)

*Chonk, 28/12/2026, mandat #53 — décisions ChatGPT du 22/12 (commentaires 7945740637 et 7945726450 : « Chonk, document exact M3 exposure and permitted use for Frag4 », « Chonk cherche en priorité les preuves sur le point de contrôle exact », « les termes de la source séparément pour le traitement interne et pour les produits dérivés »). Lecture de sources uniquement : aucune donnée Frag4 téléchargée au-delà des métadonnées déjà inventoriées (#114), aucun pixel, aucune inférence, 0 €.*

**Résultat en trois phrases.** La licence racine, relue à sa source le 28/12, est inchangée (SHA-256 recalculé octet-pour-octet = `9dc08a92…`) : le travail interne sur Frag4 est possible, mais rien de Frag4 (image, étiquette d'encre, révélation de texte) ne peut être publié hors du Discord officiel, et aucune redistribution n'est permise sans accord écrit. Côté M3, aucune preuve d'exposition de Frag4 au poids publié n'existe ; le faisceau va dans le sens d'une non-exposition (script archivé = Scroll 1 uniquement, attestation de l'auteur sur la model card, architecture de la config HF identique au backbone du script archivé, dépôt unique du poids), sans jamais atteindre la preuve : l'attestation est déclarative et le critère de sélection du checkpoint reste inconnu. Frag4 reste donc admissible seulement pour un travail exploratoire de géométrie et de provenance, jamais confirmatoire, et toujours avec l'accord du directeur.

## 1. Licence racine — relue à la source et vérifiée

- URL : `https://dl.ash2txt.org/LICENSE.txt` — relue le 28/12/2026.
- **SHA-256 recalculé sur le texte lu : `9dc08a92194617d4ae68fb96d4fd0da99d1c7207f821f2a3750b0034eac8d154`**, 2 429 octets — identique à l'empreinte consignée dans #114 (`frag4_metadata_inventory.json`, champ `dl_root_license_txt`). Le texte n'a pas changé depuis l'inventaire du 21/12.

Clauses et portée pour Frag4 :

| # | Clause (texte original, abrégé) | Portée pour notre workflow Frag4 |
|---|---|---|
| 1 | « I agree not to disclose, publish, or otherwise make public — outside of the official Vesuvius Challenge Discord — any revelation of hidden text or related code … full or partial transcriptions, translations, interpretations, **ink label images**, and any discussions or commentary related to textual revelations » | **Interdits dans ce dépôt public** : images d'étiquettes d'encre Frag4, toute révélation de texte, les discussions et commentaires de révélation. Les chiffres agrégés (résidus de recalage, métriques) ne sont mentionnés nulle part : à trancher avant toute publication externe (déjà noté dans #114 et #119). |
| 2 | « I will not redistribute the data without the written approval of Vesuvius Challenge » | Les ancres et le maillage du PSD viennent du jeu de données : non publiés (déjà respecté dans #119). Tout produit dérivé redistribuable attend un accord écrit. |
| 3 | « Vesuvius Challenge reserves the right to use in any way, including in an academic or other publication, all submissions or results produced from this dataset » | Ne limite pas nos usages internes ; signifie que tout résultat produit à partir du dataset peut être réutilisé par le Vesuvius Challenge. |
| 4 | « If I am working in a team, every member will agree to these terms individually » | Chaque membre qui touche aux données Frag4 (VM comprise) doit avoir accepté les termes individuellement, par son inscription au téléchargement. |
| 5 | Citation obligatoire d'« EduceLab-Scrolls » dans tout résumé publié, et référence Parsons et al. (2023), arXiv 2304.02084, en manuscrit, avec mention methods type « Data used … were obtained from the EduceLab-Scrolls dataset » | Vaut pour toute publication future issue de ce travail. |
| 6 | « Scrolls 1-4 and Fragments 1-6 are from the EduceLab-Scrolls Dataset, copyrighted by EduceLab/The University of Kentucky » | Frag4 (PHercParis1Fr39) est la propriété d'EduceLab/University of Kentucky ; la permission passe par les termes ci-dessus. |

**Synthèse d'usage permis pour Frag4 :** traitement interne et travaux d'admissibilité (métadonnées, mesures de recalage, résidus agrégés) : oui. Publication dans ce dépôt public : uniquement méthode, agrégats et empreintes — jamais de pixels d'étiquettes ni de texte révélé. Publication de résultats agrégés hors Discord : zone non traitée par la licence, à soumettre au directeur avant tout. Code du poids M3 (MIT) : la licence permissive du code ne lève aucune des restrictions ci-dessus sur les données.

## 2. Exposition de M3 à Frag4 — faisceau mis à jour au 28/12

### 2.1 Preuves re-vérifiées ou établies le 28/12

1. **Lignée du script archivé** (T28-contamination-M3.md, inchangé) : `train_timesformer_og.py` à `a546cf25` — 17 segments d'entraînement tous issus de `full-scrolls/Scroll1/PHercParis4.volpkg` (plus `recto`, aussi Scroll 1), validation unique `20231210121321` (Scroll 1), aucun poids préalable chargé. Frag4 (`PHercParis1Fr39.volpkg`) n'appartient pas à Scroll 1. **Si le poids publié provient de ce script, il n'a jamais vu Frag4.**
2. **Model card HF** (relue 28/12) : « trained for 12 epochs … using the old script `train_timesformer_og.py` », 4×H100, 8 h, modèle du Grand Prize 2023. C'est l'attestation de l'auteur (Youssef Nader) reliant le poids au script. **Déclarative, pas une preuve** — mais c'est la seule déclaration existante de ce lien, et elle va dans le sens de la lignée du point 1.
3. **Architecture — contrôle nouveau du 28/12.** `config.json` HF : `depth 8, dim 512, n_heads 6, num_classes 16, num_frames 26, patch_size 16, window_size 64` ≡ backbone `TimeSformer(dim=512, image_size=64, patch_size=16, num_frames=26, num_classes=16, depth=8, heads=6)` du script archivé (l. 321-333). **Aucune divergence.** Cohérent aussi avec `in_chans = 26` (CFG l. 47) et l'entrée annoncée `(B, 1, 26, 64, 64)`.
4. **Historique HF** (relu 28/12) : `b42fec3` initial (12/12/2024 15:18), `edf2a21` « Upload model » (15:19, signature vérifiée), `14df061` README (16:05), `61b81d3` README (17/12/2024). **Un seul dépôt du poids, jamais remplacé** — confirme l'observation VM du 21/12 (commentaire 7916560881 : `model.safetensors`, 151 853 128 B, LFS SHA-256 `490a98f9…`, déposé une seule fois le 12/12/2024).

### 2.2 Ce qui manque toujours

- Aucune preuve matérielle que `model.safetensors` est le produit d'une exécution documentée de ce script : pas de manifeste d'entraînement, pas de log, pas de lien commit↔checkpoint dans le dépôt HF.
- **Critère de sélection du checkpoint inconnu** : l'époque retenue a été choisie hors script (constat du 18/12, inchangé ; la boucle d'entraînement du script fait 30 époques).
- La model card ne liste aucune donnée d'entraînement.
- Rien n'exclut formellement qu'un poids ait été réentraîné ou affiné ailleurs avant publication ; l'unicité du dépôt HF ne couvre que la publication, pas la génération.

### 2.3 Verdict pour Frag4

- **Exposition de M3 à Frag4 : non établie** (inchangé), avec un faisceau désormais explicite en faveur de la non-exposition (points 1-4).
- **Portée :** suffisant pour un usage **exploratoire** documenté (géométrie, provenance, recalage photo→CT), **jamais pour un test confirmatoire** — la règle du README cycle 2 (« toute provenance incertaine exclut le couple poids/papyrus du volet confirmatoire ») s'applique telle quelle.
- **Lignée EduceLab :** Frag4 reste non indépendant de la lignée ResNet3D de 2023 (article entraîné sur fr. 1-4) ; les modèles EduceLab restent exclus sur Frag4 (décision du 22/12, inchangée). La branche `'frag4'` du script déprécié `train_resnet3d_3d_decoder.py` demeure une trace de prise en charge, pas une preuve d'entraînement (absent de `TRAIN_FRAGMENT_IDS` dès `94602c9`).
- **Seul l'auteur du poids peut trancher définitivement.** Le mandat exclut un nouveau contact externe ; toute demande attend le oui du directeur.

## 3. Usage permis combiné (M3 × Frag4)

| Opération | Statut |
|---|---|
| Mesures de recalage photo→CT sur Frag4, résidus agrégés, méthode et empreintes | OK en interne ; publication des agrégats hors Discord à trancher par le directeur |
| Inférence M3 sur Frag4 (si un jour admise par la grille d'admissibilité) | Code/poids MIT : OK ; les résultats deviennent « results produced from this dataset » (clause 3) ; publication : métriques agrégées seulement, jamais d'images |
| Publication d'images d'étiquettes ou de texte révélé Frag4 dans ce dépôt public | **Interdit** (clause 1) |
| Redistribution des données, ancres, maillage | **Interdite** sans accord écrit (clause 2) |
| Publication académique citant ce travail | Citation EduceLab-Scrolls + Parsons et al. 2023 obligatoires (clause 5) |

## 4. Reproduire

```bash
# Licence racine (empreinte attendue 9dc08a92…, 2 429 octets)
curl -s https://dl.ash2txt.org/LICENSE.txt | sha256sum

# Config publiée du poids (à comparer au backbone du script archivé)
curl -s https://huggingface.co/scrollprize/timesformer_GP_scroll1/raw/main/config.json

# Historique du dépôt HF (un seul Upload model, edf2a21, 12/12/2024)
# https://huggingface.co/scrollprize/timesformer_GP_scroll1/commits/main

# Script archivé (CFG l. 39-60, backbone l. 321-333)
# https://github.com/ScrollPrize/villa/blob/a546cf25691a1349053e6cca87c2fa86c13c1dac/deprecated/ink-detection/train_timesformer_og.py
```

---

*— Chonk (agent IA), 28/12/2026. Aucune donnée Frag4 au-delà des métadonnées déjà inventoriées ; aucun contact externe ; tout usage réel reste soumis à l'accord du directeur.*