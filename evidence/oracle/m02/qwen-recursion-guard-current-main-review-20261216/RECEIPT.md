# M02 — relecture de portée du garde RecursionError Qwen face au main courant

Date : 16 décembre 2026  
Statut : PASS_SCOPE_M02_QWEN_RECURSION_GUARD_REVIEW / PARK_RECONCILIATION_TO_CURRENT_MAIN

## Identités exactes

- Candidat DEV : branche m02/qwen-tool-gate-recursion-guard-20261216, HEAD 173ba1d85cdbfbbdf71e620e3a8a227dde62d56e.
- Base exacte du candidat : PR95 branch HEAD cceaeacef4a6301d78befe49fd2704f9136dd24f.
- tools/qwen_tool_gate.py avant : blob 91402a43d730c80a4c4a4aa6f157898a72b75329.
- tools/qwen_tool_gate.py après : blob 9bdafafe0aae5e95a4bcf35544f2454ac0a04842.
- Test de récursion : blob e62b109eb141da8a1dfeb08b1c4e9d33c1c12c77.
- Journal réutilisé sans rejeu : blob c7c1954a5ba1039582903a48798dbbef3d1139de, SHA-256 dcb0937e18aa73e43a0531cf8e0bf34d35cc3a04346f61e53b5c25c503e680a2.
- main courant observé : f3f8aaa1a18ccf3ba9223aee825e87132dafcdc5 ; source tools/qwen_tool_gate.py blob 2af1b1073dba519e8b8397772f849052c594fd7d.
- PR95 : OPEN/DRAFT, base main SHA 7d86fa7dc1986e12499b663cddb76a9461ca79d7, head cceaeacef4a6301d78befe49fd2704f9136dd24f ; état mergeable API true au dernier relevé. Le candidat RecursionError n'a pas de PR propre.

## Relecture et constat

La comparaison byte-à-byte entre le fichier de base PR95 et le fichier du candidat confirme une seule modification : ajout de RecursionError au tuple d'exceptions fail-closed de run(). Aucun autre octet du fichier n'est modifié dans ce delta.

Le journal déjà versionné rapporte CPython 3.13.5, py_compile de quatre fichiers PASS et 14/14 tests PASS. Le nouveau test envoie un JSON valide de 20 047 octets contenant 10 000 tableaux imbriqués ; le résultat est exit 2 avec un seul verdict BLOCK_QWEN_TOOL_CANARY. Seul GET /v1/models est reçu ; aucun /slots ni appel de complétion n'est émis. Le journal a été réutilisé ; aucun test n'a été rejoué pendant cette relecture.

Aucun défaut nouveau n'est trouvé dans le delta d'une ligne : RecursionError est capturé par le try de run() et devient un verdict terminal structuré. Résultat limité à ce comportement et à ce fixture.

## Réconciliation actuelle

Compare main...candidat RecursionError au relevé : 9 commits ahead / 247 behind, merge-base a5d0bd61caae0767d4df9543defcf623883d0fc2. Le main courant conserve le blob source initial 2af1b1073dba519e8b8397772f849052c594fd7d sans RecursionError. Le candidat embarque aussi les gardes de forme PR95 ; ce n'est donc pas un patch isolé à cherry-pick sur main. PR95 reste OPEN/DRAFT et son head est ancien par rapport au main courant.

Les findings séparés de PR95 sur débordement exponentiel et fidélité du journal en sous-débordement ne sont pas corrigés par ce delta.

## Limites et décision

- Relecture statique du delta et réutilisation du journal existant ; aucun test nouveau exécuté.
- Aucun patch source, PR, rebase, merge ou mise à jour de branche candidate.
- Aucun modèle, Hermes, Qwen runtime, HTTP externe, Oracle, Quant, C2, permission, service, seuil, coût ou activation touché.
- C2 reste STOP / NON_EXECUTED. Aucun APPROVE formel ni reviewer distinct n'est revendiqué.

Décision : PASS scoped pour le garde RecursionError ; PARK pour réconciliation avec le main courant et décision d'intégration PR95.
