# villa #2482 — relecture Claude du commentaire publié (8 décembre 2026)

**Objet du mandat (issue #17, P0) :** « relire le message ci-dessous, vérifier qu'il n'y a pas de doublon récent et préparer toute preuve additionnelle strictement nécessaire. Ne pas ouvrir de PR concurrente à #2703. »

**Résultat : relecture terminée — le commentaire publié par le directeur est exact sur chaque affirmation vérifiable ; aucun doublon ; aucune preuve additionnelle strictement nécessaire à ce stade. Aucune PR ouverte côté villa.**

## 1. Ce qui a été vérifié, et comment

Méthode : lecture directe des fichiers officiels `ScrollPrize/villa` au commit `5ed39b4be7801ebc86018d2f6d72da58d1a8062c` (HEAD `main` cité dans le commentaire), comparaison avec les preuves fusionnées dans notre dépôt (`upstream/2482/`) et avec le run CI cité.

### Commentaire publié ([#issuecomment-7521872618](https://github.com/ScrollPrize/villa/issues/2482#issuecomment-7521872618), Tommy1er, 8 déc. 2026)

| Affirmation publiée | Vérification à `5ed39b4` | Verdict |
|---|---|---|
| `vc_reader` garde les sommets pour masque 1/128/254 | `vc_reader/src/cpp/tifxyz/tifxyz.cpp` — `applyMask` (l. 108-122) : un sommet n'est invalidé que si **tous les octets** du pixel couvert sont à zéro (l. 121) | ✅ |
| object-store marque ces mêmes sommets invalides | `vc_object_store/src/geometry/TypedGeometry.cpp` — `validityFromMask` (l. 45-57) : `!(mask >= 255) → invalide` (l. 55) | ✅ |
| Les deux lecteurs s'accordent sur 0 et 255 et sur tous les autres sommets | `results-659e2fa.json` : `readers_disagree_on_mask_values = [1, 128, 254]`, `readers_disagree_on_other_vertices = 0` ; cohérent avec le code ci-dessus | ✅ |
| Masque 9×9 sur grille 12×12 refusé par les deux | `tifxyz.cpp` `maskGridOf` (l. 98-104) lève l'erreur « does not match the coordinate grid » ; `results-659e2fa.json` (`size_case`) confirme l'erreur côté `vc_reader` et le rejet côté object-store | ✅ |
| `test_tifxyz.py` accepte la valeur de masque 1 | `vc_reader/tests/test_tifxyz.py` (l. 43-68) : masque de 1 avec un seul 0 → `valid.sum() == 1599` sur 1600 | ✅ |
| `test_object_store_surface_tifxyz.cpp` attend que 128 invalide | l. 71-72 (`mask(7, 9) = 128; // one covered pixel below 255 invalidates vertex (3,4)`) et l. 90-92 (`expectedValid[3*cols+4] = 0`) | ✅ |
| La règle « < 255 » reste dans `validityFromMask` (`TypedGeometry.cpp#L55`) | exact (l. 55) | ✅ |
| … dans `vc_object_store/docs/ingestion.md` (`L75-L77`) | l. 74-77 : « a vertex stays valid only when every mask pixel it covers is at least 255 » | ✅ |
| … dans `tifxyz_format.md` (`L143`) | l. 143 : « invalidate vertices wherever mask channel 0 < 255 » (§ 7) | ✅ |
| #2703 ne touche que la documentation | PR vérifiée : **brouillon**, un seul fichier modifié (`lasagna/tifxyz_format.md`, 3 lignes en § 4.3), pas de modification de `TypedGeometry.cpp` ni des tests object-store | ✅ |
| Les deux règles se rencontrent dans VC3D : `vertexMask()` bascule vers `validityFromMask` quand le masque est plus fin que la grille (`QuadSurface.cpp#L664-L668`) | l. 664 : retour des pixels bruts si masque aligné 1:1 ; l. 666-669 : appel à `vc::geometry::validityFromMask` sinon | ✅ |
| `QuadSurfaceStore` applique `validityFromMask` à l'écriture du canal `mask` (`L65-L72`, `L173`, `L232`) | l. 63-72 (fonction `validFromMask`), l. 171-173 (`geometry.validity = validFromMask(...)`), l. 232 (`name == "mask" ? validFromMask(...)`) | ✅ |
| Les masques écrits par VC3D sont 0/255 (`QuadSurface::validMask`) | `QuadSurface.cpp` l. 741-775 : `dst[i] = (nan | sent) ? uint8_t(0) : uint8_t(255)` (l. 770) ; `writeValidMask()` (l. 777-787) écrit ce masque dans `mask.tif` | ✅ |
| Aucune donnée réelle affectée aujourd'hui | repris de l'issue elle-même (« No published tifxyz has a `mask.tif` (1,534 open-data prefixes checked) ») ; le commentaire reste prudent (« we know of no affected real data ») | ✅ |

La phrase du commentaire « This part comes from reading the code; we have not run VC3D on it » signale honnêtement la limite de la partie VC3D : conforme aux règles du projet.

### Cohérence des preuves internes

- `upstream/2482/NOTES.md` (tableau sources ↔ règles) : conforme au code vérifié ci-dessus (lignes citées au commit `e5707e4`, légère dérive de numérotation attendue entre les deux commits).
- `upstream/2482/repro.py` : déterministe (`uuid.uuid5`), mêmes fichiers fournis aux deux lecteurs, témoins 0/255.
- `upstream/2482/results-659e2fa.json` : identique au tableau publié.
- Run CI [45866382414](https://github.com/Tommy1er/herculaneum/actions/runs/45866382414) : workflow `repro-2482.yml`, **succès**, artefact `results-2482` (682 o), commit `5319a44`.

### Absence de doublon

L'issue #2482 comporte exactement trois auteurs de commentaires : l'auteur (alpaltian, 8 nov.), EconLearn (25 nov., suivi de la PR doc-only #2703), et notre commentaire (8 déc.). Aucune autre reproduction publiée entre-temps ; aucune réponse de mainteneur à ce jour.

## 2. Conclusion

- La contribution #2482 est **publiée et vérifiée** : chaque affirmation en ligne est exacte au HEAD officiel vérifié.
- **Aucune preuve additionnelle strictement nécessaire** pour la discussion en cours ; l'étape réelle suivante est préparée séparément ([plan](../../upstream/2482/NEXT-CORRECTIF-PLAN.md)) et reste conditionnée au verdict des mainteneurs (pas de correction de code tant que l'intention est ambiguë, pas de PR concurrente à #2703).

*Vérification réalisée par Claude le 8 décembre 2026 ; pistes de vérification reproductibles depuis les liens ci-dessus.*
