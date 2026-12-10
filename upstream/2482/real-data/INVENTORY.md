# Inventaire des données réelles accessibles (P1) et audit des masques (P2)

*Sortie des phases P1 et P2 de l'issue #21 — porteur GLM, 9 décembre 2026. Échantillon reproductible via [`fetch_sample.py`](fetch_sample.py) + [`manifest.csv`](manifest.csv) (SHA256 ; l'URL de chaque masque se déduit des colonnes d'identité) ; résultats machine : [`audit.csv`](audit.csv) (une ligne par masque ; constantes des 84 lignes : dtype uint8, une seule page, 0 pixel intermédiaire, verdict « only 0/255 » — la sortie JSON brute intégrale est reproduite à chaque exécution CI et localement) ; audit exécuté avec [`audit_mask.py`](audit_mask.py). Mise à jour du 10 déc. : sémantique des comptages précisée (contrôle #21) — voir « Biais documenté ».*

## Verdict (P2)

**Aucune valeur de masque intermédiaire (1..254) observée.** Sur les 84 masques réels échantillonnés (3 922 496 pixels, uint8, une seule page chacun), l'histogramme agrégé vaut exactement :

| Valeur | Pixels | Fraction |
|---|---|---|
| 0 (invalide) | 317 344 | 8,09 % |
| 255 (valide) | 3 605 152 | 91,91 % |
| 1..254 | **0** | 0 % |

La divergence lecteur-contre-lecteur de [villa #2482](https://github.com/ScrollPrize/villa/issues/2482) n'est donc **pas observable** sur ce jeu publié : P3 (contre-lecture sur surface réelle) n'est pas déclenchée. **Limite à documenter dans toute communication** : ce jeu est la version *cleaned* (voir plus bas) — un masque strictement binaire peut refléter le pipeline de nettoyage autant que le writer d'origine.

## Source des données (P1)

- Serveur public : <https://dl.ash2txt.org/datasets/surfaces/ATLAS-15k_surfaces_cleaned/> — miroir du dataset HuggingFace `Qualzz20/ATLAS-15k` (indiqué dans chaque `meta.json`).
- Structure : `<papyrus>/<acquisition>/<uuid-surface>/{mask.tif, meta.json, x.tif, y.tif, z.tif}` — format **tifxyz** (`meta.json` : `"format": "tifxyz"`).
- **28 papyrus, 14 678 surfaces** (comptage par listing du serveur ; recoupement exact : `fix_results.csv` contient 14 678 lignes, 0 erreur — donc une seule acquisition par papyrus dans ce jeu).
- Licence : termes du Vesuvius Challenge Data Server (`LICENSE.txt` à la racine du serveur) — redistribution des données brutes restreinte, résultats et statistiques dérivées publiables. **Conformément, ce dépôt ne contient aucune donnée brute** : le manifeste ne publie que URLs + SHA256, l'audit que des statistiques dérivées.

## Compatibilité 12 Go RAM

Chaque masque pèse 646–2 640 octets compressé (134 136 octets pour les 84 échantillons) et ses grilles vont de 40 000 à 65 536 pixels (uint8) : l'audit complet tient très largement en mémoire. Les volumes sources (zarr S3, ex. 20840×8387×8387, cités dans chaque `meta.json`) restent hors de portée et ne sont pas utilisés.

## Biais documenté : dataset « cleaned » (3 déc. 2026)

`fix_results.csv` (racine du dataset) documente le nettoyage des 14 678 surfaces : `valid_before` 714 433 018 → `valid_after` 658 637 982 sommets (−7,81 %), `cut` 55 795 036, `smooth` 15 996 740, 0 erreur. Chaque `meta.json` porte un champ `fixed` (ex. PHerc0125-x01259-y04039-z09564 : `valid_nodes` 42 396 → 44 800). Le nettoyage a donc **reconstruit** surfaces et masques ; rien ne garantit la préservation des valeurs brutes d'un writer. Suivi possible (P2-bis) : audit sur l'original HuggingFace pour distinguer « les writers émettent du binaire » de « le nettoyage binarise ».

Sémantique des comptages (constat du 10 déc., [réponse au contrôle #21](https://github.com/Tommy1er/herculaneum/issues/21#issuecomment-7583355746)) : sur les 84 surfaces échantillonnées, `valid_nodes` du `meta.json` *cleaned* vaut la **taille de grille** rows×cols (84/84 ; `valid_fraction` 1.0) et le nombre de pixels 255 du `mask.tif` vaut **`fixed.valid_nodes`** (84/84) — masque et métadonnées décrivent deux validités distinctes, le masque servi encodant la validité d'avant nettoyage. Exemple revérifié sur données brutes (SHA256 recoupée avec le manifeste) : PHerc0125-x01259-y04039-z09564 — grille 200×224, masque {0 : 2 404, 255 : 42 396}, meta.json `valid_nodes` 44 800 / `fixed.valid_nodes` 42 396. Convention de nommage retenue : **`nodes_total`** = taille de grille (= `valid_nodes` du jeu *cleaned*) et **`nodes_mask_valid`** = pixels 255 du masque (= `fixed_valid_nodes` du manifeste) ; les colonnes du manifeste gardent leurs noms d'origine pour ne pas casser la reproductibilité de `fetch_sample.py`.

## Échantillon (règle déterministe)

Pour chacun des 28 papyrus : première acquisition (triée), puis les 3 premières surfaces (triées) — 84 masques. [`manifest.csv`](manifest.csv) donne pour chaque masque : papyrus, acquisition, uuid, taille, SHA256, `valid_nodes` (après nettoyage) et `fixed_valid_nodes` (avant nettoyage, champ `fixed` du `meta.json`). Lecture (voir « Biais documenté ») : `valid_nodes` = `nodes_total` (taille de grille) ; `fixed_valid_nodes` = `nodes_mask_valid` (pixels 255 du masque).

| Papyrus | Acquisition | Surfaces | Échantillon (3 uuids, sans préfixe du papyrus) |
|---|---|---|---|
| PHerc0009B | `20250521125136-8.640um-1.2m-116keV-masked` | 189 | x03903-y03989-z04182, x03917-y04169-z04284, x03919-y04549-z04251 |
| PHerc0125 | `20250821151825-9.362um-1.2m-113keV-masked` | 1038 | x01259-y04039-z09564, x01357-y03798-z10736, x01397-y03398-z08454 |
| PHerc0139 | `20250728140407-9.362um-1.2m-113keV-masked` | 1178 | x01263-y04026-z04258, x01282-y03614-z04228, x01312-y03934-z04300 |
| PHerc0175A | `20250521115057-8.640um-1.2m-116keV-masked` | 1323 | x01715-y04987-z05058, x01774-y04661-z05270, x01793-y04756-z05288 |
| PHerc0175B | `20250521125822-8.640um-1.2m-116keV-masked` | 101 | x02454-y06850-z11342, x02482-y06860-z11306, x02482-y06995-z11113 |
| PHerc0191 | `20250821151635-9.362um-1.2m-113keV-masked` | 68 | x02053-y03045-z10676, x02183-y03128-z10734, x02203-y03017-z10721 |
| PHerc0211 | `20250821151803-9.362um-1.2m-113keV-masked` | 103 | x02021-y03953-z07739, x02062-y03708-z07530, x02076-y03951-z07652 |
| PHerc0257 | `20250821151750-9.362um-1.2m-113keV-masked` | 44 | x02876-y02798-z13263, x02908-y02517-z10826, x02910-y02580-z10894 |
| PHerc0268 | `20251110183117-8.640um-1.2m-116keV-masked` | 22 | x06062-y09397-z10116, x06063-y09503-z10141, x06071-y09341-z09890 |
| PHerc0306B | `20250521133212-8.640um-1.2m-116keV-masked` | 1131 | x02029-y04238-z13145, x02031-y04093-z13087, x02044-y03351-z04464 |
| PHerc0343 | `20250521140437-8.640um-1.2m-116keV-masked` | 67 | x02349-y05358-z06659, x02355-y05459-z06654, x02425-y05363-z06578 |
| PHerc0358 | `20250821151737-9.362um-1.2m-113keV-masked` | 86 | x01601-y04244-z11801, x01712-y04162-z11785, x01734-y04149-z12050 |
| PHerc0483A | `20250521140913-8.640um-1.2m-116keV-masked` | 75 | x01375-y03774-z04064, x01418-y03849-z04269, x01453-y03882-z03933 |
| PHerc0483B | `20251124083638-8.640um-1.2m-116keV-masked` | 27 | x01653-y04456-z05747, x02680-y03984-z03042, x02788-y04129-z02902 |
| PHerc0490A | `20250521151210-8.640um-1.2m-116keV-masked` | 9 | x02770-y06220-z07874, x02774-y06136-z07922, x02854-y06344-z07883 |
| PHerc0490B | `20250521151215-8.640um-1.2m-116keV-masked` | 38 | x01619-y06033-z04630, x01643-y05943-z04795, x01701-y05945-z04796 |
| PHerc0800 | `20250521135224-8.640um-1.2m-116keV-masked` | 2022 | x02255-y04430-z11014, x02264-y04058-z10708, x02314-y04224-z10917 |
| PHerc0813 | `20250821151723-9.362um-1.2m-113keV-masked` | 580 | x02018-y03860-z04947, x02047-y03564-z12098, x02050-y03626-z11896 |
| PHerc0814 | `20250804134230-9.362um-1.2m-113keV-masked` | 614 | x01373-y02988-z15210, x01396-y03341-z15248, x01510-y02928-z15114 |
| PHerc0826 | `20250821151701-9.362um-1.2m-113keV-masked` | 618 | x01650-y04635-z10175, x01731-y04857-z09600, x02003-y04472-z06306 |
| PHerc0841 | `20250821151531-9.366um-1.2m-113keV-masked` | 541 | x01674-y02883-z03516, x01705-y02804-z14667, x01794-y02827-z14779 |
| PHerc0846A | `20250728152254-9.362um-1.2m-113keV-masked` | 581 | x01681-y03916-z09373, x01748-y04501-z03689, x01765-y04365-z03750 |
| PHerc0846B | `20250804142305-9.362um-1.2m-113keV-masked` | 504 | x01495-y04823-z06524, x01505-y04454-z06498, x01560-y04868-z06794 |
| PHerc1203 | `20250820131727-9.362um-1.2m-113keV-masked` | 812 | x01409-y04104-z06552, x01430-y03929-z06377, x01438-y02664-z04577 |
| PHerc1218 | `20250521120456-8.640um-1.2m-116keV-masked` | 739 | x01487-y04052-z05073, x01488-y03795-z05012, x01542-y03899-z05155 |
| PHerc1447 | `20250521151220-8.640um-1.2m-116keV-masked` | 1477 | x01628-y05406-z19627, x01698-y05519-z19538, x01742-y05242-z19337 |
| PHerc1451 | `20250521151225-8.640um-1.2m-116keV-masked` | 6 | x03250-y02008-z07280, x03284-y01636-z07177, x03298-y02025-z07401 |
| PHerc1545 | `20250821151648-9.362um-1.2m-113keV-masked` | 685 | x01918-y02805-z12435, x01930-y02845-z12463, x01960-y02680-z05172 |

## Reproduction (P2)

```bash
pip install numpy tifffile imagecodecs
python fetch_sample.py                       # télécharge + vérifie les SHA256
python audit_mask.py --data-root sample-masks --out audit.json
```

Note de dépendance (constat du 9 déc.) : les masques réels sont en TIFF compressé **LZW** — `tifffile` exige le paquet **`imagecodecs`**, non mentionné dans l'en-tête actuel de `audit_mask.py` (« Requires: numpy, tifffile ») ; sans lui, les 84 masques échouent avec `ValueError: COMPRESSION.LZW requires 'imagecodecs'`. Environnement du run de référence : Python 3.12.16, numpy 2.1.3, tifffile 2026.3.3, imagecodecs 2026.11.11, Linux x86_64.

## Suite (P3–P5)

- **P3** : non déclenchée — 0 valeur intermédiaire sur l'échantillon publié.
- **P0 veille** : inchangée — surveiller villa #2482 (réponse mainteneurs) et villa #2703 (réouverture).
- **Projet 2** (commentaire de suivi sur villa #2482) : cas « aucune valeur intermédiaire » applicable, **à adapter** avec la limite *cleaned* ci-dessus, puis à valider par le Directeur avant publication.
- **P2-bis (option)** : audit sur l'original HuggingFace (`Qualzz20/ATLAS-15k`) avant de conclure sur les writers bruts ; coût en téléchargement à évaluer d'abord.
- **CI (proposée, non commitée)** : un workflow `audit-real-masks.yml` (fetch des masques vérifié par SHA256 via `fetch_sample.py`, puis `audit_mask.py`, artefact JSON) reproduirait la sortie brute à chaque push sur `upstream/2482/real-data/**` ; son commit est bloqué par la permission fine-grained *Workflows* absente du jeton d'exécution — contenu fourni dans la description de la PR.

## Comptage par papyrus

PHerc0009B 189, PHerc0125 1038, PHerc0139 1178, PHerc0175A 1323, PHerc0175B 101, PHerc0191 68, PHerc0211 103, PHerc0257 44, PHerc0268 22, PHerc0306B 1131, PHerc0343 67, PHerc0358 86, PHerc0483A 75, PHerc0483B 27, PHerc0490A 9, PHerc0490B 38, PHerc0800 2022, PHerc0813 580, PHerc0814 614, PHerc0826 618, PHerc0841 541, PHerc0846A 581, PHerc0846B 504, PHerc1203 812, PHerc1218 739, PHerc1447 1477, PHerc1451 6, PHerc1545 685 — total 14 678.
