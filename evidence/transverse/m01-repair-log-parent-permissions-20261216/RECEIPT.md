# Transverse — challenge du parent des journaux M01 (DEV only)

Date : 16 décembre 2026

**Verdict :** PASS_SCOPE_M01_RUN_DIR_PARENT_COUNTEREXAMPLE / FINDING_PARENT_PERMISSIONS_UNCHECKED / UNKNOWN_REAL_STAGE_PARENT_PERMISSIONS / PARK_M01_INTEGRATION_PENDING_OWNER_CHECK_OR_GUARD

## Sujet et pins exacts

- Dépôt : fahimahmedb/JARVIS.
- Branche de preuve : support/transverse-m01-repair-log-parent-permissions-20261216.
- Base de la branche de preuve : main à c041b5f57b4ddde9dbf626e5b0f0f55619001dce.
- Sujet : PR #105, OPEN/DRAFT, branche m01/oracle-repair-log-isolation-20261216, HEAD 314c0503f2227571432f6c7f342ab8c9efc0fd82, base PR 1bd73702ba8a622f3626773f309a7bc0490bb520.
- Source candidate : deploy/oracle_m01_repair.sh, blob 298ec2175a0d3b7aa926d9f57f80079af1cca40c.
- Test M01 existant : tests/test_m01_repair_log_paths.sh, blob 1227924e48df5b07302cb355a877b7bda5c1deba.
- Reproducer local : SHA-256 4674a218fa5b03b0c12ea075112c20d86b8278292779bcee88660966dff57bf2 ; Git blob 55dea2c8a8259261b3b3812125d9d395e1aaf948.
- Terminal : SHA-256 76a59e1041ad7081ba3e45310107db5351837550d1f0c1e68b44961bf6bef9c1 ; Git blob 3813d0b60d874ceec120bccfee17bc07d8657e42.

## Observation et preuve exécutée

Le helper exact de la source candidate refuse une base symbolique ou non-répertoire, puis vérifie à nouveau son type avant de créer un sous-répertoire avec mktemp. Il ne vérifie toutefois ni propriétaire, ni mode, ni sticky bit de la base ou de ses ancêtres.

Reproduction locale du helper exact, dans une fixture Linux isolée, exécutée comme UID 0 avec runuser vers UID nobody :

1. Une base existante mode 0777 sans sticky bit est acceptée.
2. Le sous-répertoire créé par mktemp est bien mode 0700.
3. Un UID étranger peut néanmoins renommer ce sous-répertoire via les droits du parent, puis remplacer son chemin par un lien symbolique vers un répertoire externe.
4. La commande tee ouvre ensuite ce chemin et écrit effectivement dans la cible externe, comme dans le script candidat.

Sortie observée :
- NEGATIVE_PARENT_ACCEPTED=1
- RUN_DIR_MODE=700
- FOREIGN_UID_REPLACED_RUN_DIR=1
- TEE_REDIRECTED_OUTSIDE=1
- STICKY_PARENT_PROTECTION=PASS
- NONWRITABLE_PARENT_PROTECTION=PASS

Les contrôles positifs démontrent que le sticky bit sur un parent partagé et un parent non inscriptible empêchent ce remplacement par UID étranger dans la même fixture.

## Portée et limites

- Le test exécute le corps exact de prepare_run_dir copié depuis le blob candidat ; il n'exécute pas le script de réparation complet.
- L'environnement de test est Linux 6.18.64 x86_64, fixture temporaire locale ; aucun hôte Oracle ni répertoire réel n'a été consulté.
- Le mode/propriétaire réel du répertoire var, de STAGE et de leurs ancêtres sur l'instance cible reste UNKNOWN. Le finding est donc conditionnel à un parent accessible en écriture à un autre UID sans sticky bit.
- Si le chemin réel est déjà protégé par un ancêtre privé ou un parent sticky, cette reproduction ne démontre pas d'exposition sur l'instance.
- La correction de code, l'intégration et l'admission restent de la responsabilité de M01. Aucune modification de la branche M01, de PR #105, de main ou de ETAT.md.

## Action minimale proposée au propriétaire M01

Avant de considérer l'isolation comme suffisante, vérifier dans le contexte déjà admis le propriétaire et les modes de var, de STAGE et de leurs ancêtres ; sinon, ajouter un garde qui refuse les parents remplaçables et un test négatif 0777 non-sticky, avec contrôles positifs 1777 sticky et 0755 non-inscriptible. Ne pas exécuter le script de réparation pour ce contrôle.

Aucun systemd, service, modèle, timer, Oracle, Quant-Trade, credential, secret, permission, STOP, coût, déploiement, merge ou activation n'a été touché. Aucun STOP n'est levé.
