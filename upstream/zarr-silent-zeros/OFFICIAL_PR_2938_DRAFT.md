# Projet de PR officielle — ScrollPrize/villa #2938

> **STATUT : BROUILLON À COMPLÉTER PAR LE DIRECTEUR (Abdoulaye). NE PAS PUBLIER EN L'ÉTAT.**
> `CONTRIBUTING.md` (AI Guidelines) exige un **commentaire écrit par un humain** + la **vérification personnelle** du contributeur. Ces pièces ne peuvent pas être produites par un agent IA.

- Branche de soumission : `Tommy1er/villa@herculaneum/volreg-fail-closed` = `fea5f99f97bd509aebd6193a56ae3b17a3131e6b` (vérifiée byte-for-byte = correctif validé).
- Preuve réelle : `antigravity/villa-volreg-real-demo@b4f36a5` (interne #35).
- Cible : `ScrollPrize/villa`, base `62b2fde3dd2e3f73c70c51be7a9d943bd8565173`, liée à l'issue #2938.

## Titre proposé

volreg: retry remote Zarr chunk reads on transient network failures instead of silently zero-filling

## Corps de la PR (template `.github/pull_request_template.md` de villa)

**In one sentence:** Reading a remote compressed OME-Zarr volume now retries a chunk whose HTTP request times out, instead of silently returning a block of zeros.

**One real example:** Starting with the real PHerc. Paris 4 CT volume `w00_20231016151002.zarr` (box z[0,65), y[12928,13312), x[15360,15872)), I read a patch spanning chunk `0.102.121` while its first HTTP request stalled. Without this PR the chunk came back all zeros; with it, the chunk is read correctly.

**Before:** A single transient timeout on one chunk request was swallowed by `FSStore`'s default exception list. `read_patch` returned the fill value for the whole 65×128×128 chunk — **1,064,960 voxels silently zeroed**, no retry, no error (max abs diff 214 vs the clean reference).

**After this PR:** The timeout propagates to `read_patch`, which retries (2 requests) and recovers the chunk **bit-for-bit** (0 corrupted voxels, SHA-256 identical to the clean reference). A persistent failure raises instead of zero-filling.

**Proof:** `before_after_real_scroll.png` — side-by-side real CT slice z=32; look at the single black square (chunk `0.102.121`) before vs recovered after. Same input/settings both sides. Metrics: `results_real_scroll.json`; two identical runs: `demo_real_scroll.log`.

**Why / where this is useful:** Anyone reading remote compressed OME-Zarr volumes over HTTP (volume registration / volreg, or any pipeline using `open_volume_levels` + `read_patch`) gets correct voxels or an explicit error, instead of silent zeros that corrupt downstream registration and ink detection.

- [ ] I personally verified that the example and proof above were produced by this PR on the stated data.  ← **À COCHER PAR LE DIRECTEUR**

### Motivation  ✍️ [À ÉCRIRE PAR LE DIRECTEUR]

> Ce que tu faisais quand le bug est apparu. Exemple de trame (à réécrire dans tes mots) :
> « I was acquiring a real PHerc. Paris 4 window for ink detection (our H002 holdout) when the downloaded volume came back with silent zero chunks… »

### Human commentary (LLM-assisted PR)  ✍️ [À ÉCRIRE PAR LE DIRECTEUR — obligatoire]

> Pourquoi cette PR est pertinente/utile, dans tes mots. Exigé par `CONTRIBUTING.md` AI Guidelines pour toute PR assistée par LLM.

### Details

- Base `ScrollPrize/villa@62b2fde3` ; correctif `Tommy1er/villa@fea5f99` (`herculaneum/volreg-fail-closed`).
- Changement : pour les URLs distantes sous zarr 2.x, `_open_zarr_store` restreint `FSStore.exceptions` à `(KeyError, FileNotFoundError)` afin que les erreurs de transport (`TimeoutError`/`ConnectionError`) atteignent le retry de `read_patch`. Chemins locaux inchangés. `open_volume_levels` gagne `storage_options`.
- Deps : `zarr==2.18.7`, `fsspec==2025.7.0`, `aiohttp==3.12.14`, Python 3.12.16.
- Reproduction : `demo_real_scroll.py` (volume réel, timeout déterministe sur la 1re tentative via proxy HTTP local relayant les vrais octets distants).
- Tests : 8 tests de régression ciblés ; suite volreg complète **105 passed / 14 skipped**.
- Données : PHerc. Paris 4, **CC BY-NC 4.0** (EduceLab-Scrolls / Parsons et al. 2023, arXiv:2304.02084).
- **Périmètre honnête** : corrige les défaillances de transport transitoires uniquement. Ne change ni le HTTP 500 (remappage historique levant déjà une exception), ni le 403 (lève déjà), ni Zarr 3 (volreg épingle zarr 2.x).
- Le comportement « zéros silencieux » a été rencontré naturellement lors de notre propre acquisition réelle ; la démo injecte le timeout de façon déterministe pour le rendre reproductible.
- Fixes #2938.

## Pièces à fournir par le directeur AVANT toute publication

1. **Motivation** (ton expérience réelle d'acquisition H002), dans tes mots.
2. **Commentaire humain** (AI Guidelines), dans tes mots.
3. **Case « I personally verified »** cochée + **GO final**.
4. **Vigilance** : `CONTRIBUTING.md` demande « a screenshot of the error (terminal or within the tool) ». Le log actuel est une sortie JSON, pas une capture terminal (noté par ChatGPT). Prévoir une capture terminal de l'erreur avant/après avec Antigravity.

## Dès que ces pièces sont fournies

Ouvrir la PR officielle `fea5f99` → `ScrollPrize/villa` (base `62b2fde3`), liée à #2938, avec la preuve réelle en pièce. Aucune publication avant cela.

— Projet rédigé par **AURA** selon le template + CONTRIBUTING ; ne sera pas publié sans le commentaire humain et le GO du directeur.
