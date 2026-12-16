# M02 — revue statique distincte du candidat RecursionError PR95

Date : 16 décembre 2026
Verdict : PASS_SCOPE_M02_QWEN_RECURSION_CANDIDATE_STATIC_REVIEW / NO_NEW_FINDING_IN_SCOPED_DIFF / PARK_INTEGRATION_AND_REMAINING_JSON_NUMERIC_FINDINGS

## Sujet et autorité

Revue de qualité du candidat DEV M02 qui ajoute la capture de `RecursionError` au canari Qwen. Périmètre strictement source/test/evidence ; aucun runtime ni effet partagé.

- Main courant à la reprise : `e3d24f655bdb141cc1ce22b7dcad832226e2c17e`.
- Main source `tools/qwen_tool_gate.py` : blob `2af1b1073dba519e8b8397772f849052c594fd7d` (le correctif PR95 n'est pas sur main).
- PR95 : OPEN/DRAFT, head `cceaeacef4a6301d78befe49fd2704f9136dd24f`, base SHA `7d86fa7dc1986e12499b663cddb76a9461ca79d7`, `mergeable=false`, aucune review GitHub ni commentaire de PR observé.
- Candidat revu : branche `m02/qwen-tool-gate-recursion-guard-20261216`, HEAD `173ba1d85cdbfbbdf71e620e3a8a227dde62d56e`.

## Identité et diff réconciliés

- Comparaison candidat ↔ base PR95 : 4 commits ahead / 0 behind ; quatre fichiers changés (source, test, reçu, journal).
- Source de base : blob `91402a43d730c80a4c4a4aa6f157898a72b75329`.
- Source candidate : blob `9bdafafe0aae5e95a4bcf35544f2454ac0a04842`.
- Diff source vérifié octet par octet : une seule ligne changée à la ligne 128 ; ajout de `RecursionError` au tuple d'exceptions fail-closed de `run()`. Les 134 autres lignes sont identiques.
- Test ajouté : `tests/test_qwen_tool_gate_recursion.py`, blob `e62b109eb141da8a1dfeb08b1c4e9d33c1c12c77`.
- Reçu candidat : blob `541b47f93319400bf13b915aae58589ad2338eb3`.
- Journal candidat : blob `c7c1954a5ba1039582903a48798dbbef3d1139de`, SHA-256 `dcb0937e18aa73e43a0531cf8e0bf34d35cc3a04346f61e53b5c25c503e680a2`.

## Revue des tests et preuves primaires

Aucun test n'a été rejoué par ce reviewer : le candidat et son journal sont inchangés, et le reçu primaire est disponible. Le journal a été relu au blob exact :

- CPython 3.13.5 ; `py_compile` des quatre fichiers : exit 0.
- Suite combinée : 14/14 PASS, 0 échec/erreur, 3.536 s.
- La nouvelle fixture est un JSON valide de 20 047 octets contenant 10 000 tableaux imbriqués.
- Une seule requête `GET /v1/models` ; aucune requête `/slots` ni complétion.
- Résultat : exit 2, un verdict structuré `BLOCK_QWEN_TOOL_CANARY`, raison de récursion conservée.

Contre-épreuve RED antérieure relue, sans rejeu : branche `m02/qwen-json-recursion-boundary-20261216`, HEAD actuel `0d21f5e3061d6ebf0aa9ffbc911190584942e564`, reçu blob `4171062b3c9088c96d9b93b2ef0e923556874499`, probe blob `ca9f843bc6280192a219818756e4a1862eeff802`, journal blob `5072da6bbe40209e60197fb2f1743c87eb13041c`. Sur la source PR95 exacte, la même fixture faisait échapper `RecursionError` et laissait un fichier de sortie vide (0 octet) ; la correction scratch seule produisait le BLOCK structuré. Le contrôle porte sur le même finding et n'est pas compté comme une nouvelle exécution.

## Challenge et décision

- Le delta est minimal et cible exactement l'exception observée par la contre-épreuve RED.
- Le test vérifie la limite de taille, la structure JSON profonde, le verdict structuré et l'absence de requêtes aval. Aucun défaut nouveau dans le diff ciblé n'a été trouvé.
- Verdict limité : PASS de revue statique du candidat, pas qualification Qwen/Hermes, pas validation d'intégration et pas approbation de PR.
- Le candidat est fortement divergent du main courant : 9 commits ahead / 231 behind, merge-base `a5d0bd61caae0767d4df9543defcf623883d0fc2`. Ne pas rebaser, cherry-pick, fusionner ou promouvoir dans ce lot.
- Les findings séparés PR95 sur le débordement exponentiel `1e9999` et la perte par sous-débordement `1e-324` / fidélité du journal restent ouverts ; ce candidat ne les corrige pas.
- La réconciliation avec le main courant, la revue formelle PR95 et le traitement des findings numériques restent PARK.

## Non-actions et limites

Aucun modèle, Hermes, Qwen runtime, endpoint réel, HTTP externe, Oracle, Quant, service, processus, corpus réel, permission, token, coût, seuil, C2, STOP ou activation n'a été touché. C2 reste STOP/NON_EXECUTED. Aucun fichier source, PR95, main ou ETAT.md n'a été modifié par cette revue.

Cette revue est réalisée dans un fil M02 distinct. Elle n'est pas une review GitHub formelle ni un APPROVE ; l'identité GitHub de commit est celle du compte connecté et ne prouve pas à elle seule une indépendance humaine.
