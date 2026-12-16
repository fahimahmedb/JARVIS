# M02 — revue statique distincte de la composition combinée des gardes TI06

Date : 16 décembre 2026
Verdict : PASS_SCOPE_TI06_MANUAL_FULL_SOURCE_GUARD_COMPOSITION / NO_NEW_FINDING_IN_FOUR_GUARDS / PARK_SOURCE_INTEGRATION_AND_ADOPTION

## Sujet et identités

Revue de la composition evidence-only des deux gardes de forme et deux gardes d'exclusion cache/mémoire, sans modification de source.

- Main courant à la revue : `684126d24e3a11e02d1a8c5cb25d71789b87e7c2`.
- Candidat combiné : branche `m02/ti06-combined-guards-challenge-20261216`, HEAD `a4aa99733ccb4a7d21ff8a140331279bd352ce53`.
- Comparaison au main courant : 4 commits ahead / 18 behind, merge-base `a800bffc5e97dfaa4eae68e7faebca89c9eef900`. Quatre chemins evidence-only ; branche non rebasée et non fusionnée.
- Source snapshot exact : blob `d6d6b04428c594b593fa32596186c685f57ad604`, SHA-256 `082b9a5e4d214cbae8107a012088784c048d4a1c7a9f5a0f8243501e625b3bb4`.
- Probe : blob `f9c4d34d62249ed07a2805c0c581353fb1a75482`, SHA-256 `8753aa3e4a193696e618c1300415d5f0f200a856236d6885d9bbfeeab16a3c66`.
- Journal : blob `aed174104e7128dc3f0f2f3e3bc2cdb93585de7b`, SHA-256 `4ef46e082828622d9a3dda40f4b692f3a140fb5b181df5b06e42bc88d7490c06`.
- Reçu candidat : blob `e1756c4a87920495b91be5e92b814ab4b1ac5b72`.
- Candidat v2 référencé : helper blob `50b7118abd7e79166bd5be1214a9332f1dddf66f`.

## Revue du probe

Le probe vérifie le Git blob et le SHA-256 du snapshot source exact, puis applique quatre remplacements uniques dont la cardinalité est assertée égale à 1 :

1. `check_run` retourne UNKNOWN_RUN_SHAPE avant tout `.get()` si le run n'est pas dict.
2. `check_pair` retourne UNKNOWN_RUN_SHAPE si baseline ou candidate n'est pas dict.
3. Un run cache refuse toute présence de la clé `memory`.
4. Un run mémoire refuse toute présence de la clé `cache`.

Les deux exclusions de mécanisme reproduisent la logique du helper v2 : la présence de la clé opposée est refusée même si sa valeur vaut `None`. Le probe n'importe ni ne vérifie directement le blob du helper v2 ; il compose manuellement les mêmes préconditions dans le snapshot source complet. Cette limite est explicite et le résultat est qualifié comme composition manuelle, pas consommation directe du candidat v2.

Aucun défaut nouveau n'a été trouvé dans les quatre gardes testées.

## Preuves d'exécution relues

Journal producteur exact :
- CPython 3.13.5 / Linux 6.18.64.
- 15/15 cas originaux du contrat source.
- 7/7 mutations adverses originales rejetées.
- 15/15 contre-épreuves combinées nouvelles : run/pair non-dict, membres baseline/candidate malformés, paire avec clé supplémentaire, mécanismes mélangés avec objet ou `None`, baseline avec mécanisme, paires cache/mémoire nominales.
- `py_compile` du probe et du snapshot : PASS, exit 0.
- Les paires cache et mémoire nominales restent PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM.

Journal relu au blob exact ; aucun test n'a été rejoué par ce reviewer.

## Limites et décision

- PASS scoped pour la composition manuelle des quatre gardes sur le contrat fixture complet.
- PARK de l'intégration produit et de l'adoption ; la branche est 18 commits derrière le main courant et n'est pas réconciliée.
- Le helper v2 n'est pas importé/consommé directement par le probe. Pour qualifier l'intégration de ce helper, il faut pinner son blob et le charger réellement, ou conserver explicitement la qualification « composition manuelle équivalente ».
- Le contrôle `quality.oracle_kind` non hashable reste un finding séparé du contrôleur TI06, déjà consigné par un autre lot M02 ; il n'est pas couvert par ces quatre gardes et n'est pas rejoué ici.
- La preuve ne qualifie ni cache/mémoire réel, ni contexte effectivement servi, ni qualité, ni performance, ni authenticité des reçus.
- Aucun modèle, Hermes, Qwen, backend, runtime, endpoint, réseau, Oracle, Quant, projet réel, permission, service, seuil, coût ou activation utilisé. C2 reste STOP / NON_EXECUTED.
- Aucun source TI06, helper v2, main ou ETAT.md modifié.

Prochain geste : si l'intégration est poursuivie, réconcilier la branche au main courant, garder la composition complète, décider si le helper v2 doit être importé réellement ou si la composition manuelle est la preuve voulue, puis traiter séparément le finding oracle_kind sous son lot propriétaire.

Revue menée dans un fil M02 distinct. Ce reçu n'est pas une review GitHub formelle ni un APPROVE ; l'identité GitHub du commit reste celle du compte connecté et ne prouve pas à elle seule une indépendance humaine.
