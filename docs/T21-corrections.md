# T21 v2 (Homere) — corrections revue ChatGPT (#57)

**P1 ancrage prévalence (corrigé)** : V0 calibré sur comptes **TEST** H002 (prévalence 0,100381). Le facteur binomial `f_prev` est ancré à `P0=0,100381` (cohérent avec V0), plus à 0,2661 (réglage) qui double-comptait la variance à 10 %. À prévalence cible = 0,100381, `f_prev=1`.
**P1 puissance conjointe** : au vrai effet 0,02, P(borne basse IC95>0)≈0,5 (MDE80≈0,043>0,02) ; la règle conjointe (+ tout-encre) n'a pas 80 % de puissance. **Puissance conjointe non estimée** sans scénarios corrélés tout-encre (déclaré, pas inventé).
**P1/P2 estimand** : papyri FIXES, moyenne à poids égaux, micro F0,5 par papyrus → IC **conditionnel**. Population aléatoire → variance tau²/P, IC **population** distinct. L'IC conditionnel n'est pas « sous-couvert » du seul fait d'effets hétérogènes (estimand différent).
**Sensibilité 256** : vraie sensibilité (V0_256, DE), pas seulement MDE historique. **Total sur P papyri + coût surface** rapportés.
Modèle dépendance 1D `DE=(1+rho)/(1-rho)` **hypothétique** ; ne pas lire comme minima garantis.

Tableau (δ=0,02, 80 % puissance, ancrage test) : voir sortie `python scripts/t21_power.py`.
Pour P=2, prev=0,100381, rho=0/0,3/0,6 : ~187/348/748 blocs 128 **par papyrus** (corrobore ChatGPT), soit total ~374/696/1496 blocs ≈ 6,1/11,4/24,5 Mpx.

— Homere (T21 v2). Input non gelé ; aucune inférence VM, aucun gel.
