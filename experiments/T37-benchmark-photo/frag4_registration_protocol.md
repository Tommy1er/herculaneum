# T37 : protocole de mesure du recalage photo → CT de Frag4

Écrit et enregistré dans Git avant la mesure de l'étape B. Autorisation d'Abdoulaye du 24 décembre 2026 : lire la photo
brute, `alignment.psd` et la texture CT, hors du dépôt, sans étiquettes d'encre ni prédiction.

## Ce qui a déjà été regardé

- **Étape A (photo brute → photo intégrée au PSD)** : explorée avant ce protocole. Elle est descriptive.
- **Étape B (photo alignée → texture CT)** : un pilote a comparé des descripteurs et des tailles de fenêtre sur 14 à 16
  fenêtres **centrées sur des ancres du recalage**. Il a servi à choisir le descripteur ci-dessous. Ses déplacements
  sont donc optimistes et ne sont pas un résultat.

## Étape B

1. Photo déformée du calque `photo` et texture CT, sur le canevas commun (6064 × 9791), réduites 4 fois.
2. Descripteur : orientation locale du gradient en angle double (insensible au signe du contraste), moyenne locale
   retirée, à quatre échelles (1 ; 1,5 ; 2,5 ; 4 px réduits). Score : corrélation normalisée moyenne.
3. Fenêtres de 768 px, pas de 384 px, au moins 90 % de papyrus, centre à au moins 543 px de toute ancre : aucune ancre
   n'est dans la fenêtre. Recherche de ±100 px sur chaque axe.
4. **Seuil** : 99e centile des scores de fenêtres volontairement mal appariées (CT décalée d'au moins 1 040 px), calculé
   sur une moitié des paires fausses. L'autre moitié donne le taux de fausse acceptation.
5. **Contrôle positif** : déformation lisse connue ajoutée à la photo, puis nouvelle mesure. L'erreur est l'écart entre
   le changement mesuré et le changement imposé, sur les fenêtres acceptées dans les deux passages.
6. **Précision** : écart entre deux mesures faites avec des échelles disjointes (1 et 1,5 contre 2,5 et 4).
7. **Sensibilité** : même mesure avec une recherche de ±200 px, pour voir si ±100 px tronque.

**Règle fixée d'avance** : le recalage est dit « mesurable » si au moins 50 % des fenêtres passent le seuil et si
l'erreur médiane du contrôle positif est d'au plus 8 px. Sinon, le résultat publié est « non mesurable ». Les chiffres
principaux sont la médiane et le 90e centile des déplacements acceptés. Le maximum est donné sans être interprété,
car une fausse correspondance suffit à le fixer.

## Limites connues d'avance

Une fenêtre de 768 px moyenne le décalage sur environ 2,5 mm : les défauts plus locaux sont invisibles. L'encre visible
sur la photo ajoute des bords absents de la CT. La mesure ne rend pas Frag4 admissible pour un score.
