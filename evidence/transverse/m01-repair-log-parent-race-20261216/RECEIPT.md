# Transverse — challenge du parent de RUN_DIR M01 (PR #105)

Date : 16 décembre 2026

**Verdict :** `SUPPLEMENTAL_CROSS_UID_LOG_TARGET_OVERWRITE_REPRODUCTION` / `SAME_ROOT_FINDING_AS_EXISTING_PARENT_PERMISSIONS_REVIEW` / `NO_NEW_OWNER_ACTION` / `PARK_ORACLE_REPAIR_EXECUTION`.

## Relation avec le finding déjà publié

Ce reçu est un **complément**, pas un lot indépendant ni un second finding. Le même défaut de confiance du parent `var` a déjà été reproduit et publié dans `support/transverse-m01-repair-log-parent-permissions-20261216`, reçu blob `6900b14705de501c1d2f748b061c62b8259c1be2`, commentaire #7755912661, puis réconcilié sans rejeu dans #7755966687. Ce reçu antérieur démontre déjà le renommage inter-UID et la redirection de `tee` vers une cible externe.

L'apport supplémentaire de ce reçu est uniquement un cas de conséquence plus précis : après substitution du chemin du run-dir, un second lien de nom de journal conduit `tee` à tronquer un fichier témoin 0600 appartenant au consommateur. Il renforce la gravité possible du même défaut, sans créer une nouvelle action corrective. Le finding canonique, le BLOCK conditionnel et la prochaine action M01 restent ceux du reçu antérieur.

## Identités et sources épinglées

- Dépôt : `fahimahmedb/JARVIS`.
- Base de cette revue evidence-only : `main@b66be872df2174551088c222c44baf74231ac175`.
- PR #105 : `m01/oracle-repair-log-isolation-20261216`, HEAD `314c0503f2227571432f6c7f342ab8c9efc0fd82`, base PR `1bd73702ba8a622f3626773f309a7bc0490bb520`, OPEN/DRAFT.
- Script candidat : `deploy/oracle_m01_repair.sh`, blob `298ec2175a0d3b7aa926d9f57f80079af1cca40c`.
- Test candidat : `tests/test_m01_repair_log_paths.sh`, blob `1227924e48df5b07302cb355a877b7bda5c1deba`.
- Reçu candidat : blob `07fa1fa1267ec8f7743c3d2074ebb994cd0ac201`.
- Corps exact de `prepare_run_dir()` recopié depuis le blob candidat dans le reproducer : SHA-256 `eb161058eccdca52d107abde4d4b6837bc4a53e29b6566c85852a2ed6275c83b` (514 octets).
- Reproducer versionné : blob `9bca096bf709db1abcaf2113165a4f011c0ca841`, SHA-256 `455ae2e7c8477bfe1ec3ead618fff0316a492c67549754c7c6f1718489f505db`.
- Terminal exécuté : `terminal.log`, SHA-256 `099d1c02202bc850da0dc056a520e59c543769352932cfc6d98cfe4496567cdb`.
- Pins et comparaison : `source-pins.json`.

## Fait source observé

Le script candidat fait `cd "$(dirname "$0")/.."`, puis appelle `prepare_run_dir var`. Il vérifie séparément `$STAGE/var`, mais le répertoire parent utilisé par `RUN_DIR` est le `var` du dépôt courant. Le helper refuse un parent symbolique ou non-répertoire, puis appelle `mktemp -d "$base/oracle-m01r.XXXXXXXX"`. Il ne vérifie pas le propriétaire, les bits d'écriture groupe/autres, le sticky bit ni les ACL du parent ; il ne conserve pas non plus un descripteur du parent pour l'ouverture ultérieure par chemin de `tee`.

## Contre-exemple exécuté

Environnement : conteneur Linux isolé, noyau `6.18.64 x86_64`, test exécuté le `2026-12-16T01:37:29Z`. Root a uniquement préparé les fixtures et changé leur ownership ; le helper a été exécuté sous UID 1000/GID 1001 et l'acteur adverse sous UID distinct 1001/GID 1001.

1. Parent `var` appartenant au consommateur, mode `0770`, sans sticky bit.
2. Le helper candidat crée bien un nouveau sous-répertoire privé mode `0700`.
3. L'autre UID, autorisé à écrire dans le parent de groupe, renomme ce sous-répertoire pourtant privé et remplace son chemin par un lien symbolique vers un répertoire qu'il contrôle.
4. Il place dans ce répertoire un lien `oracle-m01r-stage.log` vers un fichier témoin appartenant au consommateur, mode `0600`.
5. L'ouverture suivante par `tee "$RUN_DIR/oracle-m01r-stage.log"` suit les deux liens et tronque le fichier témoin. Le contenu passe de `preserve-me` à `cross-uid-redirection`.

Résultats réellement exécutés : `bash -n` PASS ; `PASS_PRIVATE_RUN_DIR_CREATED` ; `PASS_VICTIM_SENTINEL_PRIVATE` ; `PASS_CROSS_UID_PARENT_AND_LOG_SYMLINKS` ; `PASS_CROSS_UID_LOG_TARGET_OVERWRITE_REPRODUCED` ; `PASS_NEGATIVE_CONTROL_STICKY_PARENT` ; exit 0.

Le contrôle négatif utilise un parent mode `1770`, appartenant au consommateur : le renommage du sous-répertoire par l'autre UID est refusé et le chemin reste un vrai répertoire. Le contrôle démontre la propriété de la fixture, pas la configuration du répertoire Oracle.

## Challenge et portée du finding

La protection mode `0700` du sous-répertoire n'est pas suffisante si son parent est modifiable par un autre UID sans sticky bit : les permissions de renommage sont vérifiées sur le parent. Le contrôle actuel de type/symlink du parent ne ferme pas cette course inter-UID. Le reçu PR #105 mentionne une limite TOCTOU du même UID ; le contre-exemple ci-dessus montre une variante inter-UID conditionnelle.

**Condition matérielle non observée :** le propriétaire, mode, sticky bit, ACL et ancêtres du vrai `$PWD/var` sur Oracle sont UNKNOWN. Aucun acteur concurrent sur cet hôte n'est démontré. Ce test ne prouve donc pas une exploitation de l'hôte ni que son répertoire actuel est vulnérable.

**Correction minimale à examiner par M01 :** fail-closed sur un parent existant dont la propriété et les permissions effectives ne garantissent pas qu'un autre UID ne puisse remplacer l'entrée du run-dir ; ou utiliser un chemin de création/ouverture ancré sur un descripteur de répertoire conservé et des ouvertures sans suivi de symlink. Vérifier le `var` exact du dépôt, pas seulement `$STAGE/var`. Ne pas prétendre qu'un sticky bit quelconque suffit si le propriétaire du parent n'est pas de confiance.

## Effets et décision

- Aucun hôte Oracle, `$STAGE`, dépôt local JARVIS, fichier utilisateur, service, timer, modèle, Quant, secret, credential ou permission n'a été lu ou modifié.
- Le script M01 complet n'a pas été exécuté ; seul le corps exact du helper et le comportement de résolution du chemin `tee` ont été reproduits dans des répertoires temporaires synthétiques.
- Aucun changement au code M01, à sa branche, à la PR #105, à `main` ou à `ETAT.md`. Aucun merge, activation ou dépense.
- PR #105 reste OPEN/DRAFT. Le finding bloque uniquement la garantie de confiance du parent de `RUN_DIR` jusqu'à vérification/correction par M01 ; il ne démontre pas l'état réel du parent Oracle.
- `PARK_ORACLE_REPAIR_EXECUTION` reste inchangé : le script complet contient des commandes conditionnelles touchant le timer Quant et ne doit pas être exécuté sans admission OWNER.

**Prochaine action consommateur :** transmettre le finding à M01 ; M01 vérifie le parent exact dans son environnement DEV admis ou corrige minimalement la garde, puis exécute ses tests ciblés sur le script complet sans toucher Oracle/Quant. Le transverse ne modifie pas la branche active de M01.
