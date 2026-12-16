# M02 — revue statique distincte du candidat Qwen réconcilié au main courant

Date : 16 décembre 2026
Verdict : PASS_SCOPE_QWEN_TOOL_GATE_CURRENT_MAIN_RECONCILED_REVIEW / NO_NEW_FINDING_IN_SCOPED_DIFF / PARK_INTEGRATION_AND_OTHER_PR95_FINDINGS

## Sujet et identités

Revue du candidat Qwen tool-gate construit sur le main courant, sans modification de source ni exécution d'un modèle.

- Main exact : `23c222c0f35469c5dc1853d95865d6403aeaaad7`.
- Source main `tools/qwen_tool_gate.py` : blob `2af1b1073dba519e8b8397772f849052c594fd7d`.
- Candidat : branche `m02/qwen-current-main-reconciled-guard-20261216`, HEAD `59e965afa5d1cf06c60555d3804304b017b27295`.
- Source candidate : blob `9bdafafe0aae5e95a4bcf35544f2454ac0a04842`, SHA-256 `75ba6c0dc3acacbb0e018bc2b625da6e9f1d1ae131227bff7d3f1dec36f7d04f`.
- Tests : existant blob `cf6a7feeabaa506bb55e92cdfcf09a57acbbaf0f`, run blob `86e371a80592246175d6e542531c9a80a7f8926a`, recursion blob `e62b109eb141da8a1dfeb08b1c4e9d33c1c12c77`.
- Journal : blob `7bf0c1024e1c07771ee6f07056be3478cc5b9e6a`.
- Reçu candidat : blob `ef422127bf860594fdd67fb9c8811468fb180ec2`.
- Comparaison candidat ↔ main exact : 5 commits ahead / 0 behind ; cinq fichiers modifiés (quatre fichiers evidence/test ajoutés, un source modifié).

## Revue du delta source

Comparaison ligne à ligne du blob main au blob candidat : 4 additions / 1 deletion, sans autre changement source.

1. `/v1/models` : exige une réponse dict, `data` list et chaque item dict avant l'accès aux identifiants ; sinon BLOCK structuré `MODEL_LIST_SHAPE`.
2. `/slots` : exige l'unique entrée dict avant `.get("n_ctx")` ; sinon BLOCK structuré `SLOT_ENTRY`.
3. Le tuple d'exceptions fail-closed inclut `RecursionError`, qui n'est pas couvert par les exceptions précédentes car il dérive de RuntimeError.
4. Le test de récursion injecte un JSON valide avec 10 000 tableaux imbriqués dans un champ non utilisé ; le parseur échoue, le run émet un seul verdict BLOCK et ne fait ni GET /slots ni POST completion.

Aucun défaut nouveau dans ce delta étroit n'a été trouvé.

## Revue de la preuve d'exécution

Le journal producteur exact rapporte :
- CPython 3.13.5 ; `py_compile` PASS.
- 14 tests : 14/14 PASS, 0 échec, 0 erreur, 3,553 s.
- 7 tests de contrat historiques ; 6 tests HTTP loopback ; 1 test de JSON profond.
- Les fixtures HTTP sont liées à `127.0.0.1` et les fonctions HOST/PORT/mémoire sont patchées.
- La tentative initiale de discovery échoue uniquement à cause du répertoire/import path ; elle n'est pas comptée comme PASS. Le run corrigé depuis la racine projet passe 14/14.
- La récursion profonde retourne exit 2, un verdict structuré BLOCK, une seule requête GET /v1/models, aucun /slots ni completion.

Ces résultats sont relus dans le journal ; aucun test n'a été rejoué par ce reviewer. Le précédent reçu de revue de l'ancien candidat confirme déjà la logique de capture RecursionError ; le présent lot vérifie surtout le nouveau delta et la réconciliation au main exact.

## Challenge et décision

- Le candidat est désormais basé sur le main courant exact ; il n'a plus la divergence de 231 commits de l'ancien candidat PR95.
- PR95 reste OPEN/DRAFT et non mergeable ; le candidat actuel est une branche séparée, sans PR ni promotion.
- Les findings distincts exponent overflow `1e9999` et underflow/log fidelity `1e-324` ne sont pas corrigés et restent PARK.
- Aucune inférence sur Qwen réel, Hermes E2E, contexte 64K réellement servi, modèle, qualité de réponse ou qualification n'est autorisée par les tests loopback.

Décision : PASS scoped du patch/test actuel ; PARK de toute intégration tant que les findings numériques séparés et la revue/voie d'intégration ne sont pas résolus.

## Non-actions

Aucun modèle Qwen réel, Hermes, endpoint réel, HTTP externe, Oracle, Quant, corpus final, holdout, permission, service, seuil, coût ou activation utilisé. C2 reste STOP / NON_EXECUTED. Aucun source, PR95, main ou ETAT.md modifié.

Revue menée dans un fil M02 distinct. Ce reçu n'est pas une review GitHub formelle ni un APPROVE ; l'identité GitHub du commit reste celle du compte connecté et ne prouve pas à elle seule une indépendance humaine.
