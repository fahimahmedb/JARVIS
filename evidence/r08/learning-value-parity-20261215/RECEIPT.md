# R08 — parity inter-modules des solveurs de valeur

Date : 15 décembre 2026
Verdict : PASS_SCOPE_R08_LEARNING_VALUE_PARITY_DEV_ONLY
Décision : NO_CHANGE_REQUIRED sur le domaine commun testé.
Adoption : aucune intégration demandée ; les deux fonctions restent des outils DEV-only.

## Question expérimentale

Les deux solveurs suivants donnent-ils la même valeur optimale pour une même instance du domaine indépendant, additif et entier positif ?

- `astra3.learning.exact_value` : certificat par borne fractionnaire, sinon repli vers `astra2.strategy.portfolio`.
- `astra3.value.best_value` : programmation dynamique par capacité, sinon repli vers `portfolio`.

L'oracle de référence est une troisième implémentation indépendante par énumération de tous les sous-ensembles. Le test compare les valeurs, la faisabilité de chaque témoin et le digest de périmètre ; il ne présume pas que les plans doivent être identiques.

## Sources primaires épinglées

Snapshot Astra III : `44661d5efa3892cd41492a4eeab87c9da9242ea4`.

| Source | Git blob |
|---|---|
| `phase3/astra3/learning.py` | `01d6f0934e1c2d515c58b54c8775603e1eee2336` |
| `phase3/astra3/value.py` | `1b9c8b599835dfe563eba5810941e3ddf225664b` |
| `phase2/astra2/strategy.py` | `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e` |
| `prototypes/feedback.py` | `82e64aafaf7aa9032e69e126cecb8c3743c8e442` |

Les fragments de code exécutés sont épinglés par ces blobs. Le témoin imprime aussi leurs SHA-256 de fragment. `prototypes.information.advise` est un stub d'import non appelé ; les imports d'évidence non utilisés par les fonctions ciblées ne sont pas chargés. Ce n'est pas une exécution du graphe d'import complet.

## Domaine exhaustif

- Nombre de tâches : 1 à 4.
- Pour chaque tâche : poids dans `{1,2,3}`, valeur dans `{1,2,3}`.
- Toutes les combinaisons de ces couples, pour chaque cardinalité.
- Budget : chaque entier de 0 à 12 inclus.
- Chaque tâche est indépendante, active, fraîche, non terminée ; pas de dépendance, délai, bonus conjoint, exclusion ou effet.

Nombre exact de cas : `(9 + 9² + 9³ + 9⁴) × 13 = 95 940`.

Pour chaque cas, comparaison de :
1. `learning.exact_value` ;
2. `value.best_value(cell_limit=64)` — chemin capacité ;
3. `value.best_value(cell_limit=1)` — repli général quand la capacité dépasse la limite ;
4. l'oracle exhaustif indépendant.

Chaque plan retourné est contrôlé : clés existantes et uniques, coût total dans le budget, valeur du plan égale à l'optimum. Les trois digests de périmètre doivent être identiques. Les entrées doivent rester inchangées.

## Résultats réellement exécutés

Environnement : CPython 3.13.5, Linux x86_64.
Commande : `python3 -I -B -S witness.py` après décodage de `witness.py.gz.b64`.

- 95 940/95 940 cas : égalité des valeurs avec l'oracle ; divergence de valeur 0.
- Plans invalides : 0.
- Mismatch de périmètre : 0.
- 97 permutations inversées de l'ordre d'insertion : valeur et périmètre inchangés.
- Certificat de `learning.exact_value` : 88 456 vrais, 7 484 replis exacts.
- `best_value(cell_limit=64)` : 95 940 chemins capacité.
- `best_value(cell_limit=1)` : 86 886 chemins généraux, 9 054 chemins capacité lorsque la capacité utile vaut une cellule.
- Contrôles supplémentaires STOP, UNKNOWN, dépendances refusées et seuil de capacité : PASS.

## Contre-exemple conservé : plans témoins non canoniques

Pour `A=(poids 2, valeur 1)`, `B=(poids 1, valeur 1)`, budget 2 :

- `learning.exact_value` retourne `B` ;
- `value.best_value` retourne `A` ;
- les deux retournent la valeur optimale 1 et un plan faisable.

Le repli `portfolio` choisit le témoin de plus faible durée parmi les optima ; le DP conserve le premier témoin rencontré dans l'ordre des clés lorsque la valeur est égale. L'écart de plan apparaît dans 5 594 cas de la grille, sans écart de valeur ni violation de faisabilité.

Ce n'est pas un défaut dans le contrat publié : `best_value` promet une valeur maximale et un témoin faisable, pas un plan canonique, un ordonnancement ou une action. Les deux sorties gardent `execution_authorized=False`. Il ne faut donc pas harmoniser artificiellement le tie-break sans exigence d'un consommateur. Si un consommateur veut une identité de plan stable, il devra demander un contrat de départage explicite ; ce serait un lot distinct.

## Échec initial et correction du test

Le premier fixture de frontière attendait le chemin capacité avec `cell_limit=4` alors que le nombre de cellules requis était 6. L'assertion de test était erronée ; aucun écart de solveur n'était observé. Le seuil a été corrigé à 6/5, le run complet a réussi, et le premier log est conservé dans `initial.log`. Le code des solveurs n'a pas été modifié.

## Décision et limites

`NO_CHANGE_REQUIRED` pour la valeur optimale et la faisabilité des témoins dans le domaine exhaustif ci-dessus. La différence de tie-break est explicitement documentée et non normative.

Ne démontre pas : indépendance réelle des tâches, exactitude des valeurs métier, qualité sur des données de production, avantage de performance, gain d'intelligence, N4/N5, intégration ou activation. Les cas synthétiques ne sont pas une qualification du consommateur.

Aucun code source, main, ETAT, PR23, runtime, modèle, Oracle, Quant, projet réel, permission, coût ou activation n'a été modifié.

## Artefacts publiés

Branche : `support/r08-learning-value-parity-20261215`.
Le témoin est archivé en gzip puis base64 ; reconstitution :
`base64 -d witness.py.gz.b64 | gzip -d > witness.py`.

- `witness.py.gz.b64` — blob `8d5d40cd65d144e488c854068b9adcf58817c3f2`.
- `terminal.log` — blob `9fdd5676c66d5da4292c7d508c67ba08b59df22f`.
- `initial.log` — blob `b79887533303decbabc96ad15f3b093b859c8760`.
- `SHA256SUMS` — blob `51ed8a5dfbd6c50ac52bafe747a14497f2943ff9`.

Les blobs sont sur une branche de preuve séparée. Aucun patch de production n'est proposé.
