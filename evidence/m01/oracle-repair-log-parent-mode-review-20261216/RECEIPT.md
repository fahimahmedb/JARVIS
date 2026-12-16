# M01 — contre-épreuve du mode du répertoire parent des journaux de réparation

Date : 16 décembre 2026

**Statut :** `PASS_SCOPE_M01_REPAIR_PARENT_MODE_CHALLENGE` / `FINDING_PARENT_WRITABLE_ACCEPTED` / `PARK_ORACLE_REPAIR_EXECUTION`

## Identité et périmètre

- Dépôt : `fahimahmedb/JARVIS`
- Branche evidence-only : `m01/oracle-repair-log-parent-mode-review-20261216`
- Branche source inspectée : `m01/oracle-repair-log-isolation-20261216`
- HEAD source au contrôle : `314c0503f2227571432f6c7f342ab8c9efc0fd82`
- Main courant observé avant publication : `9fab1e3595730b6a4aa22f0b73afe411f3c2c236` (mise à jour M02 uniquement).
- Source candidate : `deploy/oracle_m01_repair.sh`, blob `298ec2175a0d3b7aa926d9f57f80079af1cca40c`.
- Test de chemin existant : `tests/test_m01_repair_log_paths.sh`, blob `1227924e48df5b07302cb355a877b7bda5c1deba`.
- Reçu source : `evidence/m01/oracle-repair-log-isolation-20261216/RECEIPT.md`, blob `07fa1fa1267ec8f7743c3d2074ebb994cd0ac201`.

Ce lot est une contre-épreuve locale complémentaire. Il ne modifie ni le script source, ni le test existant, ni la branche source, ni `main`.

## Preuves réellement exécutées

1. Copie scratch du script complet candidat et du test versionné : `git hash-object` a retrouvé exactement les blobs source `298ec2175a0d3b7aa926d9f57f80079af1cca40c` et test `1227924e48df5b07302cb355a877b7bda5c1deba`.
2. `bash -n` sur le script de réparation complet : exit 0. Le script n'a pas été exécuté.
3. Harnais versionné lancé contre le script complet, non un stub : 5/5 PASS (base privée/unique, symlink, dangling symlink, fichier non-répertoire, ancien symlink de journal).
4. Contre-épreuve supplémentaire sur le corps exact de `prepare_run_dir`, dans un répertoire temporaire jetable : base existante mode `0777` acceptée ; répertoire enfant créé en `0700`. Résultat : `FINDING_PARENT_WRITABLE_ACCEPTED=REPRODUCED`.
5. Garde proposée, uniquement en scratch et non appliquée au candidat : vérification propriétaire `EUID` et absence de bits d'écriture groupe/autres. Tests : `0770`, `0777`, `1777` refusés ; `0700`, `0755` acceptés ; nouvelle base créée en `0700` ; symlink et fichier refusés.

Artefacts de ce challenge :
- Script : `test_parent_mode.sh`, blob `7cb734a0b6b0fb633c0b498e79846bfb0332b2a7`, SHA-256 `c10a108aa6af8811227818e3668f1cb1000b97880cc95b5542343711b253d059`.
- Journal : `TEST.log`, blob `9031bf5620efc7f2cd58cab1690214796eee2590`, SHA-256 `adecdb80a679c82d7f351e58b2fcb74126c682b3734366f0a4c24318299f7813`.

## Finding et portée

**Fait :** le helper refuse les bases symlink/non-répertoires, mais n'inspecte pas le propriétaire ni les bits de permissions d'une base existante.

**Test exécuté :** il accepte une base `0777` et y crée un enfant `0700`.

**Déduction limitée :** un parent sans sticky bit et accessible en écriture à d'autres utilisateurs permet à ces utilisateurs de modifier les entrées de répertoire, notamment de renommer/supprimer le répertoire enfant malgré son mode `0700`. Cela affaiblit l'isolation du chemin. Aucun remplacement concurrent ni détournement n'a été exécuté.

**Inconnues :** propriétaire, mode et ACL réels du `var` cible sur l'hôte Oracle ; présence d'un autre principal local ; résistance TOCTOU. Le résultat ne prouve donc pas une exposition sur l'hôte.

**Correction minimale à examiner :** avant `mktemp`, refuser une base existante dont le propriétaire n'est pas l'UID effectif du processus ou dont les bits groupe/autres autorisent l'écriture. La garde scratch testée n'est qu'une proposition ; elle n'est pas intégrée et ne résout pas TOCTOU.

## Décision et limites

- `PARK_ORACLE_REPAIR_EXECUTION` inchangé.
- Aucun lancement du script principal, aucun `systemctl`, aucun Oracle/Quant/modèle/benchmark.
- Aucun hôte, service, timer, processus, droit, permission, token, secret, configuration, coût ou STOP modifié.
- Aucun merge, rebase, activation ou modification de `ETAT.md`.
- Revue technique de périmètre seulement, pas d'approbation indépendante ni de qualification runtime.

**Prochain geste précis :** M01 examine ce finding sur le script candidat exact, fait la correction minimale dans un lot distinct si elle est retenue, puis demande une revue distincte ; l'exécution reste interdite sans admission OWNER nouvelle.
