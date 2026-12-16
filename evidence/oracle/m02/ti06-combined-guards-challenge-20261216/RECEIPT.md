# M02 — composition intégrée des gardes TI06 (evidence-only)

Date : 16 décembre 2026  
Statut : \`PASS_SCOPE_M02_TI06_COMBINED_GUARD_COMPOSITION\` / \`PARK_SOURCE_INTEGRATION_AND_ADOPTION\`

## Identités exactes

- Source TI06 : branche \`m02/ti06-context-cache-memory-evidence-contract-20261216\`, HEAD \`8974c53e76245f7ddee287c9dbf49cb68de9e79d\`.
- Snapshot source : \`source_snapshot.py\`, copie exacte de \`evidence/oracle/m02/ti06-context-cache-memory-evidence-contract-20261216/challenge.py\`, Git blob \`d6d6b04428c594b593fa32596186c685f57ad604\`, SHA-256 \`082b9a5e4d214cbae8107a012088784c048d4a1c7a9f5a0f8243501e625b3bb4\`, 10 814 octets.
- Candidat v2 de forme/single-mechanism : branche \`m02/ti06-malformed-run-shape-candidate-v2-20261216\`, HEAD \`44ee964f297e937e8518c4e155d5e3d04725d911\`, \`shape_guard_v2.py\` blob \`50b7118abd7e79166bd5be1214a9332f1dddf66f\`, SHA-256 déclaré au canon \`d343e24dd4b62fd227601d2fea66ce1aa8cfc3e224b90f3e8658d93cbb143a83\`.
- Composition précédente des gardes de forme : branche \`m02/ti06-full-contract-shape-guard-composition-20261216\`, HEAD \`95a09c6362f1fbdd7c85c5b3ccd37b7b12d5de7a\`.
- Base de cette preuve evidence-only : \`main\` observée à \`a800bffc5e97dfaa4eae68e7faebca89c9eef900\`.

## Question et méthode

Vérifier si les deux préconditions de forme déjà testées et les deux exclusions de mécanisme du candidat v2 peuvent coexister dans le contrat TI06 complet sans supprimer les contrôles originaux.

Le snapshot exact a été obtenu depuis GitHub ; son Git blob SHA-1 et son SHA-256 ont été recalculés et correspondent. \`probe.py\` applique quatre remplacements uniques, chacun contrôlé par une cardinalité de correspondance égale à 1 :

1. \`check_run\` retourne \`UNKNOWN_RUN_SHAPE\` avant tout \`.get()\` si le run n'est pas un dictionnaire.
2. \`check_pair\` retourne \`UNKNOWN_RUN_SHAPE\` si baseline ou candidate n'est pas un dictionnaire.
3. Un run \`cache\` refuse la présence de la clé \`memory\`.
4. Un run \`memory\` refuse la présence de la clé \`cache\`.

Les deux conditions de mécanisme reproduisent la logique de \`shape_guard_v2.py\` ; le candidat lui-même n'est pas importé comme remplacement du contrôleur complet. Aucun autre contrôle source n'est retiré.

## Vérification réellement exécutée

Environnement : CPython 3.13.5, Linux-6.18.64-x86_64-with-glibc2.41.

Commande exécutée : \`python3 probe.py\` sur le snapshot local vérifié.

- Cas originaux du contrat source : 15/15 PASS.
- Mutations adverses originales : 7/7 rejetées.
- Contre-épreuves combinées nouvelles : 15/15 verdicts attendus.
- Les paires nominales cache et mémoire restent \`PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM\`.
- Les mélanges cache+mémoire sont rejetés, y compris lorsque la clé de l'autre mécanisme vaut \`None\`.
- Les formes run/pair malformées retournent \`UNKNOWN\` structuré.
- \`py_compile\` du probe et du snapshot : PASS (exit 0).

Journal : \`run.log\`, Git blob \`aed174104e7128dc3f0f2f3e3bc2cdb93585de7b\`, SHA-256 \`4ef46e082828622d9a3dda40f4b692f3a140fb5b181df5b06e42bc88d7490c06\`.

Probe : \`probe.py\`, Git blob \`f9c4d34d62249ed07a2805c0c581353fb1a75482\`, SHA-256 \`8753aa3e4a193696e618c1300415d5f0f200a856236d6885d9bbfeeab16a3c66\`.

## Limites et décision

- Résultat limité à une composition déterministe sur source synthétique exacte. Aucun modèle, Hermes, Qwen, backend, cache/mémoire réel, performance, oracle humain, corpus final, holdout, runtime, endpoint, réseau, Oracle ou Quant n'a été utilisé.
- Aucun patch n'a été appliqué à la source TI06, au candidat v2, à \`main\` ou à \`ETAT.md\` par ce lot.
- Cette preuve ne qualifie ni l'authenticité des reçus, ni le contexte réellement servi, ni la qualité ou le niveau intellectuel.
- C2 reste \`STOP / NON_EXECUTED\`. Aucun accès, seuil, permission, service, coût ou activation modifié.
- Aucun APPROVE formel ni revue indépendante distincte n'est revendiqué.

Décision : \`PASS\` scoped pour la composition des quatre gardes sur le contrat fixture complet ; \`PARK\` pour intégration/adoption dans le code produit. Ne pas remplacer le contrôleur complet par le fragment du candidat v2.
