# M02 — correction candidate du fail-closed sur récursion JSON du canari Qwen

Date : 16 décembre 2026  
Statut : PASS_SCOPE_M02_QWEN_RECURSION_GUARD / PASS_SCOPE_M02_QWEN_CANARY_REGRESSION_14_OF_14 / PARK_RECONCILIATION_AND_REVIEW

## Sujet et base

Ce lot transforme le finding de récursion profonde PR95 en correction DEV isolée. Il ne modifie ni PR95 ni main.

- Base exacte : commit PR95 candidat cceaeacef4a6301d78befe49fd2704f9136dd24f.
- Source avant correction : tools/qwen_tool_gate.py, blob 91402a43d730c80a4c4a4aa6f157898a72b75329.
- Branche de correction : m02/qwen-tool-gate-recursion-guard-20261216.
- Source après correction : blob 9bdafafe0aae5e95a4bcf35544f2454ac0a04842.

## Diff minimal

Une seule entrée ajoutée au tuple d'exceptions fail-closed de run() : RecursionError. Le reste du fichier est byte-identique au candidat PR95.

Le comportement attendu est maintenant : une récursion excessive dans un JSON reçu produit un verdict BLOCK_QWEN_TOOL_CANARY, exit code 2 et un journal terminal structuré, plutôt qu'une exception non gérée et un fichier vide.

## Tests exacts

- tests/test_qwen_tool_gate.py : blob cf6a7feeabaa506bb55e92cdfcf09a57acbbaf0f, 7 tests existants.
- tests/test_qwen_tool_gate_run.py : blob 86e371a80592246175d6e542531c9a80a7f8926a, 6 tests de flux HTTP loopback existants.
- tests/test_qwen_tool_gate_recursion.py : blob e62b109eb141da8a1dfeb08b1c4e9d33c1c12c77, nouveau test de récursion profonde.
- tools/qwen_tool_gate.py corrigé : blob 9bdafafe0aae5e95a4bcf35544f2454ac0a04842.

## Exécution réellement effectuée

Environnement : CPython 3.13.5, Linux, scratch isolé.

- py_compile des quatre fichiers : PASS, exit 0.
- Suite combinée : 14/14 PASS, 0 échec/erreur, 3.536 s.
- La fixture nouvelle renvoie un JSON valide de 20 047 octets avec 10 000 tableaux imbriqués ; le serveur n'est lié qu'à 127.0.0.1.
- Le test reçoit seulement GET /v1/models ; aucune requête /slots ni complétion n'est émise.
- Le résultat est exit 2, un seul verdict BLOCK_QWEN_TOOL_CANARY, et la raison de récursion est conservée.
- Les 13 tests existants restent verts : appel exact, portée outil, refus multi-appels/contenu, sorties exactes, modèle/slots, NaN, duplicate JSON key, métadonnées malformées, alias, refus d'écrasement et flux synthétique proof/abstention/injection.

Journal complet : run.log, blob c7c1954a5ba1039582903a48798dbbef3d1139de, SHA-256 dcb0937e18aa73e43a0531cf8e0bf34d35cc3a04346f61e53b5c25c503e680a2.

## Limites et décisions

- Candidat DEV isolé uniquement ; aucun PR créé, aucun merge, aucune promotion.
- La branche est basée sur le commit candidat PR95 cceae..., pas sur le HEAD courant main ; réconciliation au main et revue distincte PARK.
- Cette correction ne résout pas les findings séparés PR95 de débordement exponentiel 1e9999 ni de sous-débordement 1e-324 / fidélité du journal. Ces limites restent ouvertes et ne sont pas déclarées corrigées.
- Aucun modèle, Hermes, Qwen runtime, endpoint réel, Oracle, Quant, C2, STOP, permission, service, seuil, coût, activation ou projet réel utilisé ou modifié.
- Le test qualifie le contrôle local synthétique uniquement ; il ne prouve ni inférence Qwen, ni contexte 64K effectif, ni Hermes–Qwen E2E, ni C2.

