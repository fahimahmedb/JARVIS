# M06 — revue consommateur R08 science.discriminate

Date : 15 décembre 2026
Périmètre : revue documentaire/source-scoped du candidat R08, sans adoption ni intégration.

## Décision

- `PASS_SCOPE_M06_CONSUMER_REVIEW_WELL_FORMED_FINITE_DOMAIN`
- `NO_CHANGE_REQUIRED_FOR_VALID_DAG_DOMAIN`
- `PARK_ADOPTION_PENDING_INPUT_SHAPE_GUARD_AND_M02_REVIEW`

La preuve R08 est utile à conserver pour la qualification synthétique finie de `predict` / `discriminate`. Elle ne démontre ni causalité réelle, ni validité des hypothèses, ni utilité en production, ni expertise F29, ni capacité active de JARVIS.

## Identités réconciliées

- Main au début de la revue : `27d60dcce2c0a4f4afa96545ba00e8e82084d222`.
- Candidat R08 : branche `support/r08-science-discriminate-oracle-20261215`, HEAD `594c56e35734355a73ad24485d5651797edbb037`, identique au HEAD de branche au contrôle.
- Comparaison du candidat à sa base `18377efba072ab86415e91659278559b4da1b136) : 5 commits ahead / 0 behind ; trois fichiers ajoutés exclusivement sous `evidence/r08/`, aucun code produit.
- Source Astra III : branche `research/astra-intelligence-phase3`, HEAD `44661d5efa3892cd41492a4eeab87c9da9242ea4`, identique au snapshot épinglé.
- `science.py` blob `71a281f1179d338ce9fe873266b0b865b94824fa`.
- `strategy.py` blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`.
- `tests/test_science.py` blob `4c02a6fdab963d40f4192c361396cff6ae5bfdaa`.
- Reçu R08 blob `1c070b0519bde6d18fc8761b21d90c7bdbf94ad2`, témoin blob `a7fe9e271085b75c147ec75eec52d0219ac1734a`, terminal blob `b388d459c808bf55d14d609a63858cd7c44ccae1`.

## Contrôles effectués

1. Reçu, témoin et terminal R08 lus ; le run producteur n'a pas été rejoué.
2. Le fragment `predict` / `discriminate` embarqué dans le témoin correspond exactement à celui du `science.py` épinglé.
3. Les helpers `require`, `natural`, `label`, `impact` et `frontier` embarqués correspondent individuellement aux définitions du `strategy.py` épinglé.
4. Le terminal source rapporte Python 3.13.5, exit 0, 2 500 scénarios, 57 694 comparaisons de prédiction, 2 500 comparaisons du sélecteur, 2 500 contrôles d'invariance d'ordre, 276 renommages et huit frontières/contre-exemples. Ces chiffres sont repris du terminal R08, pas d'une nouvelle exécution M06.
5. Le scope est celui des fragments source et d'un domaine synthétique binaire fini. Le package complet/import graph n'a pas été exercé ; aucun modèle, runtime, Oracle, service Quant, donnée de projet ou consommateur de production n'a été utilisé.

## Challenge M06 — forme invalide de modèle

Le `discriminate` épinglé exécute `next(iter(models.values())).keys()` avant de valider que chaque valeur de `models` est un dictionnaire. Le cas `models={"M1": None}` atteint donc un accès `.keys()` et lève `AttributeError`, au lieu d'être rejeté par le garde `require`.

Reproduction isolée du seul accès source concerné, en Python : `AttributeError: 'NoneType' object has no attribute 'keys'`. Ce contrôle n'est pas une exécution du package ni une réfutation du résultat sur les modèles DAG bien formés.

Correction minimale proposée au propriétaire R08 : valider `all(type(m) is dict for m in models.values())` avant l'accès aux clés, puis ajouter un test de régression qui attend un refus contrôlé. M06 ne modifie pas les sources appartenant à R08.

## Limites et prochaine action

- Le défaut de forme invalide n'invalide pas la comparaison à l'oracle sur le domaine bien formé testé ; il limite la robustesse de l'interface d'entrée.
- La source Astra III reste sur sa branche de recherche ; elle n'est pas présente dans le HEAD `main` examiné. Cette qualification ne constitue donc pas une intégration à `main`.
- La revue M06 est scoped ; aucune revue M02, adoption, merge, promotion ou activation n'est revendiquée.
- Prochaine action : R08 peut appliquer le garde minimal et ajouter le test de forme invalide ; La revue consommateur M02 n'est pas observée ici ; elle reste à effectuer avant toute adoption si le parcours l'exige. Reconsidérer l'adoption seulement sur les nouveaux SHA et le reçu actualisé.

Aucun code R08, code source de `main`, PR28, PR90, runtime, modèle, Oracle, service Quant, permission, coût, donnée de projet ou activation n'a été modifié. Ce commit est evidence-only ; ETAT n'est pas modifié dans cette branche.
