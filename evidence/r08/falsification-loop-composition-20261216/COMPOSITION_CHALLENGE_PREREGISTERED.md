# F01/C11 — challenge addendum pré-enregistré avant le run final

**Statut :** `POST_REVIEW_CHALLENGE_PREREGISTERED_NOT_RUN`  
**Date :** 2026-12-16  
**Parent protocole :** `7cd8bb9c6a1689d50b3fc7d4647b8f51031a9e73`.

## Origine et statut du run exploratoire

Un premier essai exploratoire non publié (8 cas, même fixture et même code source) a validé les cas prévus par le protocole précédent. Le challenge du wrapper a ensuite identifié un chemin non couvert : si l'entrée `experiments` omet entièrement `placebo_noise`, le wrapper pouvait encore rendre `CONDITIONAL_ONLY` et conserver un survivant sans contrôle négatif. Cet essai exploratoire n'est pas le terminal final et n'est pas compté comme preuve confirmatoire.

Le présent addendum gèle le traitement de ce chemin et d'un second cas d'ambiguïté avant le run final. Il ne modifie pas les critères scientifiques originaux, ne transforme pas le run initial en preuve confirmatoire et ne revendique aucune revue indépendante.

## Challenge pré-enregistré

1. **Placebo absent :** si `placebo_noise` est absent de `experiments`, le wrapper doit retourner `UNKNOWN`, aucun survivant, aucun design sélectionné, aucune sortie de falsification primaire et `execution_authorized=False`. Il ne doit pas interpréter l'absence du contrôle comme un contrôle réussi.
2. **Plusieurs designs non dominés :** ajouter un alias de fixture ayant exactement la même intervention, lecture et coût que `queue_cut`. Si `discriminate` retourne plusieurs designs, le wrapper doit retourner `UNKNOWN` sans choisir arbitrairement le premier.
3. **Régression :** les huit cas du protocole précédent restent exigés : les deux vérités synthétiques, issue primaire inconnue, placebo échoué/veto, placebo seul/no-winner, baseline incompatible, budget nul et issue placebo inconnue.

## Critères d'acceptation

- Le témoin doit lire les designs effectivement renvoyés par `discriminate`.
- Une seule sélection admissible permet de dériver les prédictions via `predict` puis de les transmettre à `falsifiers`.
- L'absence du contrôle négatif et l'ambiguïté de sélection restent UNKNOWN, jamais un succès.
- Le veto agrégé du placebo prévaut sur tout survivant primaire.
- Toutes les sorties restent `execution_authorized=False` et `promotion=False`.
- Aucun seuil, modèle, observation, coût ou donnée n'est ajouté au protocole scientifique original.

Le prochain run final sera exécuté seulement après ce commit. Les résultats restent synthétiques DEV, même auteur, sans preuve de causalité réelle, d'intégration, d'utilité, F29 ou N4/N5.
