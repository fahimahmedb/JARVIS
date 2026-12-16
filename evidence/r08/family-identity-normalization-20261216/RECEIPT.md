# R08 — reçu du complément d'identité des libellés de famille

Date : 2026-12-16. Branche evidence-only : `support/r08-family-identity-normalization-challenge-20261216`.

## Canon et pré-enregistrement

- Base `main` relue avant création : `e3d24f655bdb141cc1ce22b7dcad832226e2c17e`.
- Pré-enregistrement publié avant exécution : commit `1fd89b6db0d78d492adec4cadce15b3eb1812997`, blob `3c1eeeddaff6f745bfe8d92f895bdcf3e0ce4d47`.
- Sources d'entrée relues sur leurs pins GitHub : Astra II `astra2/evidence.py` blob `137383196ff4c4dc61f27bf937859edf06decdf5` ; stratégie M02-TI blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0` ; reçu R08 combiné initial blob `11ad50f321d828ed145747cf87531bb5846b1445`, puis addendum final blob `63188f19695b01a5e2e89d9d67636b0eaf839576` (même runner) ; runner combiné blob `ee260230590870b1ba6f9e0706615378f02e3c8e`.

## Non-chevauchement vérifié après exécution

Le commentaire R08 #7758199297 a révélé le lot préexistant `support/r08-independence-unit-contract-20261216` @ `e5d69639a030129280beca837977889dd651397c`. Son reçu `35e6b87c479cdcbb4773d87de0ea899d38e7cf52`, son témoin `7c0b0a308fa77d6611fb241f4fb5b3bcf70570cd` et son terminal `0af33333dd26e273b4cf92b72caf04ab372204f1` ont été lus sans rejeu. Ce lot traite l'unité statistique et la dépendance de cluster ; il ne teste pas les alias de libellés. Le présent lot est donc conservé comme complément strict sur la normalisation de `family` pour une partition de transfert, sans nouvelle décision `origin` vs `family`.

## Test réellement exécuté

- Environnement : CPython 3.13.5, Linux 6.18.64 x86_64, base Unicode 15.1.0.
- Commande : `python3 -I -B -S family_identity_challenge.py`.
- Résultat : exit 0 ; 6/6 tests PASS ; 6 normaliseurs, 9 paires synthétiques.
- Script Git blob `a404cfec44a17f29ac5d61eeca6e2fcecdd86a5f`, SHA-256 local `bdbe476d7c7df769db065dee6d8cdee552d1585e2cf1a417391e8703382de897`.
- Terminal Git blob `492b08b9f43bbe840444df883c4fe9c37700147b`, SHA-256 local `bed9964521eeb2ce4345129419873bee96fc23429aadd6053610751635678c54`.
- Proposition documentaire blob `dd9c6634b13d5001092c01b141a89764cc6f5499`, SHA-256 local `40fb0bbc876dec34a924342d787a71722d9f8ec6779f061f3f8d54db95ae9cce`.
- Réconciliation de périmètre blob `33826f331103d23b8d9c5b4e9149403817698b96`, SHA-256 local `52cd296142f4244efb2868af481cb7f1b86d84a6e55d008e1154c45449d6dd13`.

## Résultat et décision bornée

`REJECT_TEXT_NORMALIZATION_AS_FAMILY_IDENTITY` / `UNKNOWN_CANONICAL_FAMILY_IDENTITY_AND_CUSTODY` / `NO_CHANGE_REQUIRED_TO_ASTRA_SOURCE` / `PARK_CONSUMER_INTEGRATION_AND_ADOPTION`.

Aucune normalisation testée n'a zéro faux négatif et zéro faux positif. Le namespace réduit une collision de libellé local mais ne rétablit pas l'identité sémantique ; le casefold peut fusionner des IDs opaques distincts dans un espace explicitement sensible à la casse. Cette conclusion est limitée aux neuf paires synthétiques pré-enregistrées.

Un hash de manifeste ne prouve pas la vérité du regroupement. Le risque qu'un manifeste sépare deux origins issus d'une même lignée est un contre-exemple déduit, pas une observation de corpus réel. L'unité statistique reste celle du lot R08 préexistant et la décision M02 ; ce complément ne la modifie pas.

## Portée exclue

Aucun corpus réel ou masqué, F7, holdout, solution, oracle final, modèle, inférence, runtime, réseau, Oracle, Quant, projet réel, credential, permission, service, coût, activation, source Astra, consommateur M02/M03, main ou ETAT modifié. Aucun critère ou seuil changé. C2 `STOP/NON_EXECUTED` et N4/N5 `BLOCK` inchangés. Activité physique de l'ancien chat R08 non observable : `UNKNOWN`.

Aucun test du lot `independence-unit-contract` ni des trois cas mixed-cohort existants n'a été rejoué. La revue distincte M02/M06 et la décision du propriétaire du contrat restent nécessaires. Ce reçu n'est ni une intégration, ni une adoption, ni une qualification de l'indépendance statistique.
