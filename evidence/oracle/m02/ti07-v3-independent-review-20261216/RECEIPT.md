# M02 — revue statique distincte du candidat intégré TI07 v3

Date : 16 décembre 2026
Verdict : PASS_SCOPE_M02_TI07_V3_STATIC_REVIEW / PARK_REAL_REFERENCE_PROVENANCE_AND_ADOPTION / UNKNOWN_NORMATIVE_STATUS_OF_ADDED_RATER_FIELDS

## Sujet et identités

Revue du candidat evidence-only v3 qui ajoute un précontrôle fail-closed avant la logique source TI07. Aucun changement de code ni de critère.

- Main canonique à la reprise : `a691755e6b6e334278e2e9fa663575565c2b7718`.
- Candidat v3 : branche `m02/ti07-integrated-guard-v3-20261216`, HEAD `536b0b315455279a0bcf7622c1da4eb175dcd985`.
- Probe/candidat : blob `8478b49e4f6204508488ba666257b5529151bd05`, SHA-256 `7e608f9e32c629ae9b3d5c5bcda4dd6ac7304ac712390312b4a9196891173f75`.
- Journal : blob `f88320aeb863b2277df732cf09dab8847abd7c8a`, SHA-256 `1c88039dae0d4abb7b4fa7c6dd3b9ce1866fcd8d3d36237e1431d6379abf93c0`.
- Reçu candidat : blob `eb4dc7c8a1d412b743eb4830a8e92d7d1cd5ff2c`.
- Source de référence : `challenge.py`, commit `0d8b9899a16308bdb3fe651042f6f2618592cb1f`, blob `079714c2f8ec08310618782478ffa3f857bc25f4`.
- Comparaison candidat ↔ main courant : 3 commits ahead / 15 behind, merge-base `45d4028abe1119cb02ad0800a9e8a98b8293af18`. Le candidat reste evidence-only et n'est pas fusionné.

## Vérification de la fidélité source

Le candidat définit `source_check(p)` comme copie de la fonction source `check(p)`. Comparaison ligne à ligne des deux blocs : 83 lignes chacun, égalité exacte après renommage de `def check` en `def source_check`. Le blob source comparé est `079714c2f8ec08310618782478ffa3f857bc25f4`.

`check_v3(p)` appelle `precheck(p)`, retourne immédiatement BLOCK/UNKNOWN si le précontrôle échoue, puis appelle la copie exacte `source_check(p)`. Le garde est donc intégré à l'entrée candidate `check_v3`, pas au `check()` original du fichier source, à un produit ou à un runtime.

## Revue des contrôles et preuves

Lecture statique du candidat et du journal ; aucun test n'a été rejoué par ce reviewer.

- Typage strict du packet, claim, level, domain, scope, family, horizon fini positif, critical_failure booléen exact.
- Contrôles de provenance candidate, référence qualifiée/indépendante et scope, rôle requis N4/N5.
- Identifiants auteurs/raters/arbitre validés comme chaînes non vides, sans espaces périphériques, uniques et séparés avant tout `set()`.
- Rat ers et arbitre doivent porter les drapeaux blind/independent/identity_hidden/variant_order_hidden/human/qualified et un SHA-256 syntaxiquement valide.
- Statistic et metric_axes typés avant les tests d'appartenance.
- Les 21 nouveaux contre-exemples couvrent notamment les 5 TypeErrors, NaN/infini, critical_failure absent ou mal typé, IDs blancs/paddés, doublons et champs humains/qualification manquants.
- Le journal rapporte 21/21 cas source, 8/8 mutations adverses, 5/5 TypeErrors source reproduits, 15/15 faux PASS source reproduits, 1/1 cas déjà refusé conservé, 21/21 nouveaux contre-exemples rejetés/UNKNOWN, et un contrôle positif d'arbitre valide.
- Le contrôle SHA tout-zéro reste accepté comme syntaxiquement valide ; c'est une limite explicitement consignée.

Aucun défaut nouveau n'a été trouvé dans le précontrôle pour les formes JSON et contre-exemples testés. Cette conclusion ne vaut pas preuve exhaustive contre toute entrée Python arbitraire ni qualification d'une personne réelle.

## Limites de contrat et décision

Le candidat exige `human`, `qualified` et `qualification_receipt_sha256` pour chaque rater et arbitre. Les sources canoniques MANDAT/ROADMAP consultées exigent une référence crédible, des oracles indépendants et une évaluation humaine, mais ne spécifient pas explicitement ces trois champs pour chaque évaluateur. Leur statut comme champs normatifs reste UNKNOWN ; ne pas les rendre obligatoires par simple intégration technique ni modifier les critères après observation.

Le hash est seulement syntaxique : le SHA tout-zéro passe, et aucun registre de personnes de confiance, reçu authentique, custodian, preuve d'identité ou indépendance réelle n'est vérifié. Le candidat ne démontre aucun niveau N1–N5.

- PASS limité à la revue statique de la fidélité source et du précontrôle v3.
- PARK de l'adoption, de la qualification réelle et de l'intégration dans un contrôleur/produit tant que provenance humaine et statut normatif des champs ne sont pas établis.
- Prochain geste admissible : confirmer le contrat exact des champs rater/arbitre, obtenir une preuve de référence et de custody indépendante, puis faire une revue distincte de l'intégration au contrôleur réel. Aucun test C2.
- Aucun modèle, Hermes, Qwen, runtime, final/holdout, oracle humain réel, corpus, réseau, Oracle, Quant, projet réel, permission, service, seuil, coût ou activation utilisé.
- Aucun source, candidat v3, main ou ETAT.md modifié. C2 reste STOP / NON_EXECUTED.

Revue menée dans un fil M02 distinct. Ce reçu n'est pas une review GitHub formelle ni un APPROVE ; l'identité GitHub du commit reste celle du compte connecté et ne prouve pas à elle seule une indépendance humaine.
