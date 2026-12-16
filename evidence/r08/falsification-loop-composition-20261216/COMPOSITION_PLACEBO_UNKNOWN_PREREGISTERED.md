# F01/C11 — verdict du placebo non observé, pré-enregistrement complémentaire

**Statut :** `POST_REVIEW_PLACEBO_UNKNOWN_PREREGISTERED_NOT_RUN`  
**Date :** 2026-12-16  
**Finding M06 :** #7755756732  
**Parent evidence :** `4aa3c91ff46aa36ad8e83085587680ad12b0c72a`.

## Motif

M06 a accepté le raccord sélection → prédiction → falsification, mais a constaté que le verdict attendu lorsque l'issue placebo est inconnue n'était pas explicitement gelé. Le précédent run 10/10 reste un résultat DEV post-revue ; il ne devient pas rétroactivement confirmatoire pour cette condition.

## Verdict fixé avant le run complémentaire

Pour un design primaire sélectionné et une issue primaire qui correspond à une seule hypothèse, si l'issue du placebo est absente ou non booléenne :

- le statut agrégé doit être exactement `UNKNOWN` ;
- aucun survivant, gagnant ou confirmation primaire ne peut être retenu ;
- la ligne placebo de chaque hypothèse doit conserver sa clé dans `unknown` ;
- `execution_authorized=False` ;
- `promotion=False`.

Ce cas est distinct du placebo contradictoire : si le placebo observé contredit les prédictions des deux hypothèses, le statut reste `VETO`, les deux hypothèses sont invalidées par le contrôle négatif, aucun survivant n'est conservé, et l'autorité reste fausse.

## Test complémentaire pré-enregistré

Réutiliser les mêmes modèles, observations, design, budget, source pins et oracle synthétiques. Ne modifier aucun seuil ni donnée.

1. Issue primaire correspondant au modèle médiateur ; issue placebo `None`.
2. Exiger `UNKNOWN`, aucune entrée dans `survivors`, clé placebo présente dans `unknown` pour les deux hypothèses, `execution_authorized=False` et `promotion=False`.
3. Comparer au cas déjà testé où le placebo vaut `False` alors que les deux modèles prédisent `True` : `VETO`, deux contradictions, aucun survivant.
4. Rejouer le témoin addendum complet en processus frais uniquement après ce commit, pour vérifier la régression.

Ce complément est un challenge de contrat DEV post-revue, pas une réplication confirmatoire indépendante. Le pré-enregistrement original reste de chronologie `UNKNOWN` selon M06 #7755491589. Même auteur pour témoin et oracle ; revue distincte nécessaire. Aucun source Astra, modèle, runtime, Oracle, Quant, projet réel, droit, coût, activation, main, ETAT ou STOP modifié.
