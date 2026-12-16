# Addendum — contrôle des répertoires d'entrée du stage Oracle

Date : 16 décembre 2026

**Statut :** `PASS_SCOPE_M01_STAGE_INPUT_PATH_CHALLENGE` / `FINDING_STAGE_PARENT_WRITABLE_ACCEPTED` / `PARK_ORACLE_REPAIR_EXECUTION`

## Source et exécution

Source candidate exacte : `deploy/oracle_m01_repair.sh`, blob `298ec2175a0d3b7aa926d9f57f80079af1cca40c`.

Le script vérifie que `$STAGE` et `$STAGE/var` ne sont pas des liens symboliques et que `$STAGE/var` est un répertoire. La fonction Python `read()` refuse un fichier lien symbolique, non régulier ou supérieur à 4 MiB. Ces contrôles ne vérifient ni propriétaire ni permissions des deux répertoires parents.

Test scratch-only : création d'un stage synthétique et de son `var` en mode `0777), avec un reçu factice. Les contrôles de chemin passent et `read()` accepte le reçu. Aucun contenu réel n'a été lu.

- Script de test : `test_stage_parent_mode.sh`, blob `43633da61e2fd92e18eab5122d7746d2f4a60a1b`, SHA-256 `27b70842c6a04eca35781ce92269dc5475e7690a580e0ece3a75aca0313e4949`.
- Journal : `STAGE_PARENT_MODE.log`, blob `635039d4c95915d4102398e1b9afdb59fc32ecc1`, SHA-256 `7728307b8c0156e0aac2001429ccaed85de57d73468059cc9ed0325628223ce7`.
- Résultat : `FINDING_STAGE_PARENT_WRITABLE_ACCEPTED` et `FINDING_STAGE_RECEIPT_READ_ACCEPTED`.

## Correction minimale candidate, non intégrée

Le même garde de répertoire proposé dans le reçu parent-mode doit couvrir les trois chemins de confiance : `$STAGE`, `$STAGE/var` et le `var` de sortie utilisé par `prepare_run_dir`. Il vérifie le propriétaire égal à l'UID effectif et l'absence de bits d'écriture groupe/autres.

Contre-épreuve scratch de ce garde : stage et var en `0777` refusés ; stage en `0755` et var en `0700` acceptés. Le garde n'est pas appliqué au script candidat. Le mode, propriétaire et ACL réels de l'hôte Oracle restent UNKNOWN ; la course TOCTOU reste non qualifiée.

## Décision

Ce résultat élargit la correction minimale à examiner, sans prouver une exposition sur l'hôte. Aucun script de réparation, systemd, Oracle, Quant, modèle, timer, permission réelle, token, secret, STOP, coût ou service n'a été touché. Aucun merge, rebase, activation ou modification de `ETAT.md`.

`PARK_ORACLE_REPAIR_EXECUTION` reste inchangé ; revue distincte et nouvelle admission OWNER restent nécessaires.
