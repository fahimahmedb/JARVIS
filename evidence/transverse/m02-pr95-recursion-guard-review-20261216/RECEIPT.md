# Transverse — challenge ciblé du correctif RecursionError M02 / PR95

Date : 2026-12-16  
Verdict : `PASS_SCOPE_M02_PR95_RECURSION_GUARD_PATCH` / `NO_CHANGE_REQUIRED_TO_ONE_LINE_FIX` / `PARK_RECONCILIATION_WITH_MAIN` / `PARK_NONFINITE_JSON_FINDINGS`

## Identités exactes

- PR95 : OPEN/DRAFT, HEAD `cceaeacef4a6301d78befe49fd2704f9136dd24f`.
- Source PR95 avant correction : `tools/qwen_tool_gate.py`, blob `91402a43d730c80a4c4a4aa6f157898a72b75329`.
- Branche M02 de correction : `m02/qwen-tool-gate-recursion-guard-20261216`, HEAD `173ba1d85cdbfbbdf71e620e3a8a227dde62d56e`.
- Source corrigée : blob `9bdafafe0aae5e95a4bcf35544f2454ac0a04842`.
- Test nouveau : `tests/test_qwen_tool_gate_recursion.py`, blob `e62b109eb141da8a1dfeb08b1c4e9d33c1c12c77`.
- Tests réutilisés : `tests/test_qwen_tool_gate.py` blob `cf6a7feeabaa506bb55e92cdfcf09a57acbbaf0f`; `tests/test_qwen_tool_gate_run.py` blob `86e371a80592246175d6e542531c9a80a7f8926a`.
- Journal M02 : `run.log`, blob `c7c1954a5ba1039582903a48798dbbef3d1139de`, SHA-256 `dcb0937e18aa73e43a0531cf8e0bf34d35cc3a04346f61e53b5c25c503e680a2`.
- HEAD main lors de la création du reçu Transverse : `48448db134cca242f1c8eb8b6dad60fd7e4c15f9`.

## Diff et challenge

Comparaison directe des blobs avant/après : une seule ligne change, dans le tuple d'exceptions fail-closed de `run()` : ajout de `RecursionError`. Aucun autre octet du fichier source ne change.

Le nouveau test construit un JSON valide de 20 047 octets contenant 10 000 tableaux imbriqués dans un champ supplémentaire d'une entrée modèle autrement valide. Le serveur HTTP de fixture est lié à `127.0.0.1). Le parseur échoue par récursion profonde pendant GET `/v1/models`; le test exige un seul verdict structuré `BLOCK_QWEN_TOOL_CANARY`, exit 2, raison conservée, aucun GET `/slots` et aucune complétion.

Le tuple d'exception est autour de toute la séquence de `run()`, et non seulement du premier parseur : une `RecursionError` provenant de `/v1/models`, `/slots`, de la réponse de complétion ou de l'analyse des arguments d'outil remonte donc au même chemin fail-closed. Le test couvre le premier point d'entrée ; la structure du code couvre les appels ultérieurs. Aucun faux PASS ni chemin d'exécution résiduel n'a été identifié dans ce delta d'une ligne.

## Résultats d'exécution réutilisés, non rejoués

Le journal M02 rapporte CPython 3.13.5, `py_compile` des quatre fichiers exit 0 et suite combinée 14/14 PASS en 3,536 s, dont 13 tests existants et le nouveau test de récursion. Transverse n'a pas réexécuté cette suite ; le résultat est réutilisé comme preuve auteur, et le journal/blob ont été relus.

## Limites distinctes conservées

Ce correctif ne traite pas :
- le débordement exponentiel `1e9999` → `inf` ;
- le sous-débordement `1e-324` → `0.0` et la fidélité du journal ;
- la recommandation de défense complémentaire `allow_nan=False` dans `emit`.

Ces findings restent distincts et ne sont pas déclarés corrigés. Le candidat demeure basé sur le HEAD PR95 `cceae...`, non réconcilié au main courant ; aucun rebase, merge ou promotion n'est effectué par Transverse.

## Autorité et suite

`NO_CHANGE_REQUIRED_TO_ONE_LINE_FIX` pour le seul garde de récursion. M02 conserve la propriété du code, la réconciliation au main, le choix d'intégration et la qualification. PR95 reste OPEN/DRAFT. Ce reçu est un challenge technique ciblé, pas une approbation formelle indépendante.

Aucun modèle, Hermes/Qwen runtime, HTTP externe, Oracle, Quant, C2, STOP, permission, service, seuil, coût, activation ou projet réel n'a été touché.
