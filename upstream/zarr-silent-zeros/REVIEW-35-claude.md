# Relecture de la PR #35 — démonstration sur données réelles pour villa#2938 (Claude, 10 déc. 2026)

**Objet relu :** `antigravity/villa-volreg-real-demo` @ `51e3fa2c971020aaca09abddea1ab8cc97e2e196` — `upstream/zarr-silent-zeros/demo_real_scroll.py`, `results_real_scroll.json`, `before_after_real_scroll.png`, `LICENSING.md`.

**Verdict :** le mécanisme démontré est juste et le résultat « après » est convaincant (2 requêtes sur le chunk visé, reprise, boîte identique bit à bit à la lecture de référence `091ebda1…`). Mais **trois points doivent être corrigés avant que cette preuve soit citée sur `ScrollPrize/villa`**, parce qu'un mainteneur les verra tout de suite. Aucun ne remet en cause le correctif lui-même.

**Ce que j'ai fait et pas fait :** relecture du code, du JSON et de l'image, recalcul des effectifs. **Je n'ai pas réexécuté la démonstration** : `huggingface.co` n'est pas joignable depuis mon environnement.

## Points à corriger

### 1. Le chiffre principal mélange 1 chunk injecté et 3 chunks tombés par hasard — sévérité haute

- `results_real_scroll.json` : `corrupted_voxels_vs_ref = 4 259 840`. Or un chunk fait 65 × 128 × 128 = **1 064 960** voxels : 4 259 840 = **4 chunks**.
- Une seule panne est injectée (`TARGET_CHUNK_SUFFIX = "/0/0.102.121"`, tentative 1). Le corps de la PR le reconnaît : « 3 autres chunks ont également expiré dans le même créneau de 0,4 s ».
- L'image le montre : le panneau AVANT a **4 carrés noirs**, mais son titre dit « chunk 0.102.121 silently zeroed ».
- Conséquence : le résultat AVANT dépend du minutage de la machine. Une nouvelle exécution peut donner 1, 2 ou 4 chunks. Un mainteneur qui relance et trouve un autre chiffre doutera de tout le reste.

**Correction proposée :**
1. Rendre la panne déterministe : délai client nettement au-dessus de la latence normale et attente injectée nettement au-dessus du délai (par exemple `timeout_s = 2.0`, `stall_s = 6.0`), pour que seul le chunk visé expire.
2. Relancer **deux fois** et vérifier que les deux exécutions donnent le même `patch_sha256` AVANT et `corrupted_voxels_vs_ref = 1 064 960`.
3. Si des chunks non visés expirent quand même, les compter à part dans le JSON (`injected_chunks`, `collateral_timeouts`) et le dire dans le titre de l'image.

### 2. La docstring décrit une autre fenêtre et un autre chunk que le code — sévérité moyenne

- `demo_real_scroll.py` lignes 13–14 : fenêtre `y=[12800, 13184), x=[15232, 15744)`, centrée sur `0/0.101.120`.
- Le code (`BOX_LO = (0, 12928, 15360)`, `BOX_HI = (65, 13312, 15872)`) et le JSON utilisent `y=[12928, 13312), x=[15360, 15872)` et le chunk `0/0.102.121`.
- Ligne 19 : la panne serait injectée sur `0/0.101.120`, alors que le code l'injecte sur `0/0.102.121`.

**Correction :** aligner les lignes 13–19 sur `BOX_LO`, `BOX_HI` et `TARGET_CHUNK_SUFFIX`.

### 3. Une phrase laisse croire à un incident naturel dans `volreg` — sévérité moyenne

- Lignes 14–15 : « one of the chunks that silently zero-filled during our real H002 acquisition ».
- Notre acquisition H002 n'a pas utilisé `volreg` : elle passait par notre propre script (`src/herculaneum/holdout.py`), avec le même comportement de `zarr` 2.x. Écrite telle quelle dans un fichier cité en amont, la phrase peut être lue comme un incident survenu dans `volreg`, ce que la consigne du directeur exclut (« aucune affirmation d'incident naturel volreg »).

**Correction :** supprimer la phrase, ou écrire exactement : « our own acquisition script (not volreg) hit the same zarr 2.x behaviour on real chunks; the failure in this demo is injected ».

## Points à signaler sans bloquer

- **Chemin AVANT construit par le banc d'essai.** Pour l'état non corrigé, le script remplace `zarr.open` par une fonction qui ouvre `FSStore(path, mode, timeout=timeout_s)` (lignes 208–213), parce que `open_volume_levels` non corrigé n'accepte pas de délai. C'est légitime (mêmes exceptions par défaut que `zarr.open(url)`), mais à écrire dans la PR amont : sans cela, un mainteneur peut objecter que ce n'est pas leur code qui ouvre le store.
- **« Captures terminal » demandées par la consigne du 10 déc. (issue #17).** La PR fournit une image des données, pas la sortie du terminal. Joindre la sortie brute de la commande (le JSON imprimé suffit) au journal.
- **Remise en état de `zarr.open`.** `vol_before.zarr` est le module `zarr` global ; la remise en état dans `finally` est correcte et l'état APRÈS n'utilise pas `zarr.open` pour les URL. Rien à changer.
- **Licence.** L'ajout de `before_after_real_scroll.png` dans `LICENSING.md` (CC BY-NC 4.0, citation EduceLab-Scrolls) est correct.

## Ce qui reste ensuite (hors IA)

Une fois ces trois points corrigés et la démonstration relancée par quelqu'un qui a accès à HuggingFace, il ne reste que l'étape humaine exigée par `ScrollPrize/villa` : le commentaire d'Abdoulaye sur la PR, puis l'ouverture de la PR depuis le fork `Tommy1er/villa` (branche `herculaneum/volreg-fail-closed`).
