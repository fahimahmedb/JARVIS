# R08 — reçu du challenge d'identité familiale

Date : 2026-12-16. Branche evidence-only : \`support/r08-family-identity-normalization-challenge-20261216\`.

## Canon et pré-enregistrement

- Base \`main\` relue avant création : \`e3d24f655bdb141cc1ce22b7dcad832226e2c17e\`.
- Pré-enregistrement publié avant exécution : commit \`1fd89b6db0d78d492adec4cadce15b3eb1812997\`, blob \`3c1eeeddaff6f745bfe8d92f895bdcf3e0ce4d47\`.
- Sources d'entrée relues sur leurs pins GitHub : Astra II \`astra2/evidence.py\` blob \`137383196ff4c4dc61f27bf937859edf06decdf5\` ; stratégie M02-TI blob \`c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0\` ; reçu R08 combiné blob \`11ad50f321d828ed145747cf87531bb5846b1445\` ; runner combiné blob \`ee260230590870b1ba6f9e0706615378f02e3c8e\`.
- Aucun code source Astra n'a été exécuté ou modifié dans ce lot ; ces pins servent à cadrer le contrat et le contre-exemple déjà reçu.

## Test réellement exécuté

- Environnement : CPython 3.13.5, Linux 6.18.64 x86_64, base Unicode 15.1.0.
- Commande : \`python3 -I -B -S family_identity_challenge.py\`.
- Résultat : exit 0 ; 6/6 tests PASS ; 6 normaliseurs, 9 paires synthétiques.
- Le blob Git du script commité \`a404cfec44a17f29ac5d61eeca6e2fcecdd86a5f\` correspond au script exécuté ; SHA-256 local \`bdbe476d7c7df769db065dee6d8cdee552d1585e2cf1a417391e8703382de897\`.
- Le blob Git du terminal \`492b08b9f43bbe840444df883c4fe9c37700147b\` correspond au journal conservé ; SHA-256 local \`bed9964521eeb2ce4345129419873bee96fc23429aadd6053610751635678c54\`.
- Proposition documentaire blob \`6a6396b79f5d7d008feb1495d453d2af83c1fff5\`, SHA-256 local \`318db8356f8c737935d85a7b84ac328bc2d44802a50feebdab5659145a7f547e\`.

## Résultat et décision

\`REJECT_TEXT_NORMALIZATION_AS_FAMILY_IDENTITY\` / \`UNKNOWN_TRUE_FAMILY_INDEPENDENCE_AND_CUSTODY\` / \`NO_CHANGE_REQUIRED_TO_ASTRA_SOURCE\` / \`PARK_CONSUMER_INTEGRATION_AND_ADOPTION\`.

Aucune normalisation testée n'a zéro faux négatif et zéro faux positif. Le namespace réduit une collision de libellé local mais ne rétablit pas l'identité sémantique ; le casefold peut fusionner des IDs opaques distincts dans un espace explicitement sensible à la casse. Le contrat proposé exige un identifiant opaque affecté par un gardien indépendant et une lignée justifiée ; un hash de manifeste ne prouve pas à lui seul la vérité du regroupement.

Le challenge du manifeste mal affecté est une limite déduite, pas une preuve d'une mauvaise affectation dans un corpus réel. La proposition complète et la matrice figurent dans \`CONTRACT_PROPOSAL.md\` et \`terminal.log\`.

## Portée exclue

Aucun corpus réel ou masqué, F7, holdout, solution, oracle final, modèle, inférence, runtime, réseau, Oracle, Quant, projet réel, credential, permission, service, coût, activation, source Astra, consommateur M02/M03, main ou ETAT modifié. Aucun critère ou seuil changé. C2 \`STOP/NON_EXECUTED\` et N4/N5 \`BLOCK\` inchangés. Activité physique de l'ancien chat R08 non observable : \`UNKNOWN\`.

La revue distincte M02/M06 et la décision du propriétaire du contrat restent nécessaires. Ce reçu n'est ni une intégration, ni une adoption, ni une qualification de l'indépendance statistique.
