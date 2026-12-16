# Transverse — revue source de M03 PR #106, quarantaine des baux sur STOP

Date : 16 décembre 2026

**Verdict :** `PASS_SCOPE_STOP_QUARANTINE_SOURCE_REVIEW` / `FINDING_RECEIPT_TEST_COUNT_STALE` / `BLOCK_CORE_TESTS_NOT_EXECUTED` / `PARK_T7_FULL_ADOPTION_LEASE_EXPIRY_AND_EFFECT_BOUNDARY`.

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

## Réconciliation après extension du témoin M03 (sans rejeu)

M03 a mis à jour PR #106 après la première revue :
- HEAD actuel : `3add8f8a86ec2ad7b18ee02ab03a54b97b07213f`.
- `jarvis/core.py` reste blob `4d34003bc6218bf993a6ebe2a93743733f6a1cf5` ; `tests/test_core.py` reste blob `57cc43a41a8cb89f79dcac57ae86bfb9c5503cbe`. Le code examiné n'a donc pas changé.
- Nouveau witness : blob `2b1a9427205b686d1bf9b194093302c29caa7328`.
- Nouveau terminal : blob `b412c9c231f1056e55f9f2bb09d2dba69f8526ba`, 5 tests exécutés, 5 PASS, exit 0.
- Nouveau reçu M03 : blob `3d75beba52c8cfa369cd9100bee736a9daf4708f`.

Le cinquième cas rend explicite qu'un effet synthétique déjà en vol peut se terminer après STOP ; la génération/bail invalidé refuse ensuite la finalisation et RESUME ne réadmet pas A2. C'est cohérent avec le code et renforce la portée du BLOCK : le STOP du Store n'annule pas l'effet externe déjà parti. L'exécuteur réel doit contrôler STOP à la frontière d'effet ; réconciliation/idempotence protégée et lease-expiry restent des gates séparés.

**Incohérence documentaire :** le terminal indique `Ran 5 tests` / 5 PASS, et le commentaire M03 #7756238940 annonce 5/5, mais le nouveau `RECEIPT.md` blob `3d75...` indique encore « 4/4 PASS ». Ce compteur doit être corrigé à 5/5. Je n'ai pas rejoué le témoin.

Main courant désormais `f0c27834ae63bc7f685e2bde8942ed03d61c0b6e` ; la présente branche evidence-only reste basée sur `145d75...`, sans rebase. Aucun code, test produit, PR106, ETAT, runtime ou effet n'a été modifié.
