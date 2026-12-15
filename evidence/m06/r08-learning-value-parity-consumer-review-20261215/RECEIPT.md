# M06 — revue consommateur R08 learning/value parity

Date : 2026-12-15  
Statut : `PASS_SCOPE_M06_CONSUMER_VALUE_PARITY_REVIEW` / `NO_CHANGE_REQUIRED_FOR_VALUE_CONTRACT` / `NO_F29_OR_N4_N5_EVIDENCE` / `PARK_TASK_LEVEL_QUALIFICATION`

## Sujet et périmètre

Revue consommateur M06 du résultat R08 publié dans #7752210979. Question : que démontre la parité entre `astra3.learning.exact_value`, `astra3.value.best_value` et un oracle exhaustif, et quelle portée a-t-elle pour la progression intellectuelle M06 ?

Cette revue consomme les preuves R08 sans rejouer le témoin et sans modifier les solveurs, les seuils, les critères I7.g/I7.h, le corpus ou le runtime.

## Identités exactes

- Main JARVIS au contrôle : `69ffb6d018f30feca75b41bbe133fd5148394e90`.
- Branche R08 : `support/r08-learning-value-parity-20261215`, HEAD `df8c1271f6a69c219e27dd2c6cae1a34b19b1be0`.
- Reçu R08 : blob `ba337421f79bff915099ee850f58436ce67bf730`.
- Terminal final : blob `9fdd5676c66d5da4292c7d508c67ba08b59df22f`.
- Premier terminal conservé : blob `b79887533303decbabc96ad15f3b093b859c8760`.
- Manifeste : blob `51ed8a5dfbd6c50ac52bafe747a14497f2943ff9`.
- Snapshot Astra III : `44661d5efa3892cd41492a4eeab87c9da9242ea4`.
- `phase3/astra3/learning.py` : blob `01d6f0934e1c2d515c58b54c8775603e1eee2336`.
- `phase3/astra3/value.py` : blob `1b9c8b599835dfe563eba5810941e3ddf225664b`.
- `phase2/astra2/strategy.py` : blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`.
- `prototypes/feedback.py` : blob `82e64aafaf7aa9032e69e126cecb8c3743c8e442`.

La comparaison R08/main au contrôle est divergente 1 ahead / 1 behind, avec cinq chemins exclusivement sous `evidence/r08/learning-value-parity-20261215/`. Aucun fichier source, main ou ETAT n'est modifié par la branche R08.

## Consommation des résultats

Le domaine déclaré comprend 1 à 4 tâches indépendantes, 9 couples poids/valeur possibles par tâche et 13 budgets entiers. Le nombre de cas est ((9+9^2+9^3+9^4)\times13=95,940).

Le terminal final rapporte :
- 95 940 cas, aucune divergence de valeur contre l'oracle exhaustif ;
- aucun plan invalide et aucun mismatch de périmètre ;
- 97 permutations d'ordre d'insertion sans changement de valeur ni de scope ;
- 5 594 divergences de plan témoin, toutes à valeur optimale égale ;
- les gardes STOP, UNKNOWN, dépendances refusées et seuil de capacité PASS ;
- `execution_authorized=False` dans les fonctions concernées.

Le premier test de frontière, conservé dans `initial.log`, avait un seuil erroné de quatre cellules au lieu de six. Le seuil a été corrigé et le terminal complet final est PASS. L'échec initial est conservé ; il n'est pas effacé de l'historique.

La lecture des sources confirme que `learning.exact_value` retourne une valeur et un témoin faisable, et que `value.best_value` retourne également une valeur et un témoin faisable. Le contre-exemple A=(poids 2, valeur 1), B=(poids 1, valeur 1), budget 2 produit deux plans distincts mais de même valeur optimale. En l'absence de contrat de tie-break canonique, ce n'est pas une divergence de valeur ni une violation du contrat annoncé.

## Décision M06

`PASS_SCOPE_M06_CONSUMER_VALUE_PARITY_REVIEW` : le résultat R08 est cohérent pour le domaine fini déclaré. `NO_CHANGE_REQUIRED_FOR_VALUE_CONTRACT` : ne pas harmoniser artificiellement les plans témoins sans exigence d'un consommateur pour un départage déterministe.

La portée M06 reste strictement limitée :
- ce résultat valide une propriété algorithmique locale de valeur optimale et de faisabilité sur un domaine synthétique ;
- il ne teste pas l'acquisition d'une compétence, un skill candidat, une mission inédite, un transfert de famille ou de rôle, une restauration, une non-régression de connaissances, un gain net ou le temps humain ;
- il ne prouve ni l'utilité métier des valeurs, ni l'indépendance réelle des tâches, ni la performance, ni N4/N5 ;
- les imports non utilisés sont stubés et le graphe d'import complet n'est pas exécuté ;
- le témoin et l'oracle restent des artefacts de l'expérience R08, sans revue indépendante externe supplémentaire établie par ce lot.

Si un consommateur futur exige un plan stable et canonique, il devra définir explicitement le contrat de départage et ses critères avant de comparer les plans. La valeur optimale et la faisabilité restent les seules propriétés démontrées ici.

Aucun test M06, aucun modèle/runtime, aucun corpus final, aucun projet réel, aucun accès Quant/Oracle, aucun changement de code, permission, coût, seuil ou activation. Aucun rejeu du témoin R08.
