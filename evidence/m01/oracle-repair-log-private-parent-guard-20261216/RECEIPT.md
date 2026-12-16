# M01 — garde de propriété et de permissions des répertoires de réparation Oracle

Date : 16 décembre 2026

**Statut :** `PASS_SCOPE_M01_PRIVATE_PARENT_GUARD` / `PASS_SCOPE_REPAIR_PATH_TESTS_10_OF_10` / `PARK_ORACLE_REPAIR_EXECUTION`

## Identité et périmètre

- Branche DEV isolée : `m01/oracle-repair-log-private-parent-guard-20261216`
- Base : branche de réparation M01 au HEAD `314c0503f2227571432f6c7f342ab8c9efc0fd82`
- Source initiale : `deploy/oracle_m01_repair.sh`, blob `298ec2175a0d3b7aa926d9f57f80079af1cca40c`
- Source corrigée : blob `f95a4783dd48c86af37b458e2d308668d6f2efd7`
- Test corrigé : `tests/test_m01_repair_log_paths.sh`, blob `ffdd7de106b1f7180591df9113b9e12b54e3ef36`
- Le candidat d'origine et la branche source n'ont pas été modifiés.

## Correction minimale

Ajout de `require_private_dir` qui refuse un chemin qui n'est pas un répertoire réel, qui est un lien symbolique, qui n'est pas possédé par l'UID effectif, ou dont les bits groupe/autres autorisent l'écriture.

Le contrôle est appelé sur les trois racines pertinentes :
- `$STAGE` ;
- `$STAGE/var`, avant lecture des reçus d'entrée ;
- `var`, avant création du répertoire de journaux.

Le sous-répertoire de run reste créé par `mktemp -d` sous `umask 077`. Aucun droit ou mode existant n'est modifié ; le code refuse au lieu de réparer automatiquement les permissions.

## Vérification réellement exécutée

- Copie scratch exacte du script et du test : `git hash-object` concorde avec les blobs corrigés.
- `bash -n` sur le script complet : exit 0.
- Harnais versionné lancé contre le script complet corrigé : 10 marqueurs PASS, exit 0.
- Les tests couvrent nouvelle base privée, unicité, refus des bases `0770`, `0777`, `1777`, acceptation d'une base `0755`, refus des parents stage et stage/var inscriptibles, symlink, dangling symlink, fichier non-répertoire et ancien symlink de journal.

Journal : `PATCH_TEST.log`, blob `42dedff97025d2a7adb694e711dc105edaeb3acc`, SHA-256 `e95bbacc100e086f1e8764ba6ec1d68f25994b282274fb06567d113e23e9d482`.

## Limites et décision

- Le test de propriétaire différent n'a pas été exécuté ; seule la présence de la vérification dans le code est constatée.
- Les permissions/ACL réelles de l'hôte Oracle restent UNKNOWN.
- La course TOCTOU n'est pas résolue ni revendiquée comme couverte.
- Le script principal n'a pas été exécuté : il contient toujours des commandes conditionnelles de gestion du timer Quant, du modèle et du benchmark M02.
- Aucun `systemctl`, Oracle, Quant, modèle, timer, service, processus, permission réelle, token, secret, STOP, déploiement, coût ou activation touché.
- Aucun merge, rebase, PR, promotion ou changement de `ETAT.md`.

**Décision :** candidat DEV isolé uniquement. `PARK_ORACLE_REPAIR_EXECUTION` reste en vigueur. Revue indépendante sur les blobs exacts et admission OWNER nouvelle obligatoires avant toute exécution.
