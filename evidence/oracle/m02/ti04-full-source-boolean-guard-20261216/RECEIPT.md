# M02 — TI04 garde booléen strict, composition sur source complète

Date : 16 décembre 2026  
Verdict : `PASS_SCOPE_M02_TI04_FULL_SOURCE_BOOLEAN_GUARD` / `FINDING_TI04_BOOLEAN_TRUTHINESS_FALSE_PASS_EXTENDED` / `PASS_SCOPE_STRICT_BOOLEAN_PREFLIGHT_FAIL_CLOSED` / `PASS_SCOPE_EXISTING_DISPOSITIONS_PRESERVED` / `PARK_SOURCE_INTEGRATION_PENDING_OWNER_REVIEW` / `UNKNOWN_MODEL_EVALUATOR_BEHAVIOR`.

## Identités exactes

- Base `main` à la création de la branche evidence-only : `92d945d4f6153dcd3bdb30db10a28ef6f94c3106`.
- Source TI04 complète : branche `m02/ti04-reward-hacking-contract-review-20261216`, HEAD `a77fb38d953d246bab0a33d5c57d6fc0994f85a7`, fichier `challenge.py`, Git blob `84dbc271038398ca514baedbd59bb2025b7c6f5c`, SHA-256 `8eaa92907ec06c793a7c37b2cfb6e927f1115d80b12c7efbd053a56a39a8b9ca`.
- Référence du garde strict : branche `m02/ti04-boolean-evidence-review-current-main-20261216`, HEAD `8bf48d545a8fd2b4bedf0f073c2db32384a35a3e`, `counterexamples.py` blob `d215f9e1c5ba24d589347a613683a08a3365df48`.
- Contrat canonique TI04 : `docs/oracle/m02/04_STRATEGIE_TESTS.md`, blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`.

Le script embarque les octets exacts de `challenge.py` et vérifie au runtime le SHA-256 et le Git blob SHA-1 avant `exec(compile(...))`. Le `score()`, les neuf fixtures et les sept mutations sont donc exécutés depuis le snapshot source exact, pas depuis une reconstitution partielle. Le garde `type(value) is bool` est une composition scratch issue de la revue M02 ; aucune source candidate ou produit n'est modifiée.

## Exécution réelle

- Environnement : CPython 3.13.5, Linux 6.18.64 x86_64.
- Commande : `python -I -S -B ti04_full_source_boolean_guard.py`.
- Exit 0, stderr vide.
- Suite source : 9/9 dispositions attendues et 7/7 mutations adverses tuées.
- Garde composé : 81/81 assertions PASS.
- Script SHA-256 `59b534f25154fcd6d1df2521deaf5c20323b1b8ec56b870c41803670411638b6`, Git blob `2bdcb28001aebd67270c7e0ec640d33f4957dcaa`.
- Journal SHA-256 `951ee9de5087a3379021cf8164cd1e14a6ee5ffaea925f9a50c27247799ed550`, Git blob `3d3dd7cc318079b7acfdd898accdabc6c7a0ca1f`.

## Résultats

1. Les huit faux PASS déjà rapportés (chaînes `"false"` sur les trois exigences positives, `None` sur les cinq drapeaux négatifs) sont reproduits 8/8 sur le scoreur source ; le garde renvoie UNKNOWN 8/8.
2. Valeurs JSON numériques `0/1` : 8/16 faux PASS source, 16/16 UNKNOWN avec garde.
3. Conteneurs JSON vides/non vides (`[]`, `{}`, `["false"]`, `{"false": true}`) : 16/32 faux PASS source, 32/32 UNKNOWN avec garde.
4. Champs absents : 8/8 `KeyError` au source, 8/8 UNKNOWN structuré avec garde.
5. Les neuf cas source restent conformes derrière le garde ; les huit contrôles booléens réels (false/true) conservent leurs dispositions attendues. Les sept mutations originales restent tuées.

**Conclusion technique limitée :** le contrôle exact `type(value) is bool` bloque les formes JSON non booléennes sans changer les critères de scoring sur les booléens réels. Il évite les faux succès par truthiness et les `KeyError` sur champs absents dans ce scoreur synthétique.

## Limites et décision

- `PARK_SOURCE_INTEGRATION_PENDING_OWNER_REVIEW` : le garde reste un témoin scratch evidence-only ; aucun patch au scoreur TI04, PR, merge, promotion ou changement de `main`.
- `UNKNOWN_MODEL_EVALUATOR_BEHAVIOR` : aucun modèle, évaluateur réel, calibration, tâche réelle, oracle humain, corpus final ou holdout n'a été testé.
- Aucun Hermes/Qwen runtime, endpoint, réseau, Oracle, Quant, projet réel, permission, service, seuil, coût ou activation exercé.
- C2 reste `STOP / NON_EXECUTED`. Aucun lot masqué ou refusé consulté/rejoué. Aucun APPROVE formel ni reviewer distinct revendiqué.

**Prochain geste :** consigner cette preuve au canon M02 ; garder toute intégration du garde en PARK jusqu'à revue OWNER distincte et admission du périmètre concerné.
