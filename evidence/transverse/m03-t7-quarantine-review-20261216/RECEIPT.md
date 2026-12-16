# Transverse — revue source de M03 PR #106, quarantaine des baux sur STOP

Date : 16 décembre 2026

**Verdict :** `PASS_SCOPE_STOP_QUARANTINE_SOURCE_REVIEW` / `NO_NEW_FINDING_IN_STOP_RESUME_TRANSITION` / `BLOCK_CORE_TESTS_NOT_EXECUTED` / `PARK_T7_FULL_ADOPTION_LEASE_EXPIRY_REMAINS_OPEN`.

## Identités et périmètre

- Base de revue : `main@145d75fae0bf186dba8513878f3a77cf1e903da2`.
- PR #106 : `m03/t7-stop-resume-quarantine-dev-20261216` @ `7bb978f209510c2dff10c6bcf77f7163f40a169e`, OPEN/DRAFT, 5 commits ahead / 0 behind, diff limité à `jarvis/core.py`, `tests/test_core.py` et trois fichiers d'évidence.
- Core main : blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.
- Core candidat : blob `4d34003bc6218bf993a6ebe2a93743733f6a1cf5`.
- Tests candidat : blob `57cc43a41a8cb89f79dcac57ae86bfb9c5503cbe`.
- Reçu M03 : blob `a661bbb517e70877793e625ad792347cafd3595f`.
- Witness réduit : blob `4c18dd7b5aea2046d32f5fd99a0e663a8921d5f7`, terminal blob `6d739f81953c19f3883ed46a9493927939ad358d`.

## Challenge source

Le diff de production est minimal et cohérent avec le risque décrit : dans `Store.stop(value=True)`, les tâches `LEASED` du périmètre deviennent `BLOCK` avec `STOP_EFFECT_OUTCOME_UNKNOWN`, `owner` et `lease_until` sont effacés, et `generation` est incrémentée. Le `RESUME` ne les remet pas en file.

Le garde de finalisation `_active()` exige toujours le statut `LEASED`, le propriétaire et la génération correspondants, un bail non expiré et l'absence de STOP global/projet. Après la quarantaine, un ancien worker ne peut donc plus finaliser avec son bail obsolète.

Le chemin `unpark()` ne réadmet que les tâches `PARK` portant le motif `CAPABILITY_UNAVAILABLE` ; il ne remet pas les nouveaux `BLOCK` en file. La réutilisation de `BLOCK` n'introduit donc pas de réadmission automatique par cette voie.

## Résiduel matériel confirmé

Le chemin distinct de lease expiry dans `Store.claim()` reste ouvert : les baux expirés passent à `PENDING` lorsque `attempts < MAX_ATTEMPTS`, et à `BLOCK` seulement au plafond. Si un effet externe a été produit sans reçu durable avant l'expiration, une future claim peut donc encore répéter cet effet. Le reçu M03 le reconnaît explicitement ; le présent examen confirme le code source, sans rejeu.

La correction ferme le chemin STOP/RESUME, pas la totalité du finding T7. Il faut conserver `PARK_T7_FULL_ADOPTION` jusqu'à la réconciliation protégée de l'effet, à l'idempotence démontrée ou à une preuve durable que l'effet n'a pas commencé. Le choix de bloquer aussi les baux dont l'effet n'a peut-être pas commencé est un faux blocage conservateur explicite, acceptable pour ce périmètre DEV.

## Preuves et limites

Le witness M03 rapporte 4/4 PASS sur un modèle SQLite réduit, CPython 3.13.5, exit 0. Il ne charge pas le package produit. `tests/test_core.py` a été modifié mais n'a pas été exécuté ; la suite complète n'est pas qualifiée. Cette revue est statique et n'a pas rejoué le witness.

**Décision :** `NO_NEW_FINDING_IN_STOP_RESUME_TRANSITION` pour le diff examiné. Le candidat ne doit pas être promu sur la seule base du witness réduit. Les tests core ciblés puis la suite package doivent être exécutés dans un checkout isolé autorisé ; le chemin lease-expiry doit rester un gate séparé.

Aucun code M03, PR106, main, ETAT, PR99, runtime, modèle, Oracle, Quant, effet externe, permission, STOP externe, coût ou activation modifié. Aucun merge ni approbation de production.