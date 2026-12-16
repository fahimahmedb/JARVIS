# M01 — isolation des journaux de réparation Oracle (DEV only)

Date : 16 décembre 2026

**Statut :** `PASS_SCOPE_M01_REPAIR_RUN_PATH_ISOLATION` / `FINDING_REPRODUCED_OLD_REDIRECTION` / `PARK_ORACLE_REPAIR_EXECUTION`

## Sujet exact et identité

- Dépôt : `fahimahmedb/JARVIS`
- Branche isolée : `m01/oracle-repair-log-isolation-20261216`
- Base à la création : `main` `ba0e05b868fd31e590a2e0458db3c1aee9e4152f`
- Main recontrôlé pendant le lot : `85f3b6f1f16d060683faa5d1d4574de76206ca0e`
- MANDAT blob : `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`
- ETAT courant observé : blob `3b08e796324caae1f86bf89329ce3ff2a0f01624` (non modifié par cette branche)
- Script source avant correction : `deploy/oracle_m01_repair.sh` blob `9606b416a15d033617bc7bb57057ebd3dd657677`
- Script candidat : blob `298ec2175a0d3b7aa926d9f57f80079af1cca40c`
- Test candidat : `tests/test_m01_repair_log_paths.sh` blob `1227924e48df5b07302cb355a877b7bda5c1deba`

## Finding reproduit

Le script original faisait `mkdir -p var`, puis ouvrait `var/oracle-m01r-stage.log` avec `tee`. Une fixture locale a remplacé `var` par un lien symbolique vers un répertoire externe existant. La séquence exacte a écrit le journal dans la destination externe : `OLD_PATH_SYMLINK_REDIRECTION_REPRODUCED`.

Ce test a été exécuté uniquement sous un répertoire temporaire synthétique. Aucun fichier du dépôt, hôte Oracle ou répertoire utilisateur réel n'a été utilisé.

## Correction minimale candidate

- Refuser un `var` déjà symbolique ou non-répertoire.
- Créer `var` uniquement s'il est absent, sans `mkdir -p`, puis revalider son type.
- Créer un sous-répertoire de run unique via `mktemp -d` (`oracle-m01r.XXXXXXXX`), privé par `umask 077`.
- Diriger les journaux, sorties de tests, traces et JSON propres au run vers `$RUN_DIR`, afin de ne pas réutiliser de noms de fichiers potentiellement préexistants.
- Préserver les claims sous le `$STAGE/var` préalablement contrôlé.
- Ne pas modifier le flux de restauration du timer, les commandes modèle, les seuils ou les permissions.

Les deux consommateurs restant sous `var` ont été inspectés : `tools/oracle_decision_benchmark.py` blob `6abe8a60ecfc686df6a566028bf6b25f0ac90dcc` refuse un `var` symbolique et ouvre son résultat en mode exclusif `x`; `tools/create_demo_workspace.py` blob `5b318ec65bc9dea63514fb08991cb556691bb2f4` refuse également un `var` symbolique avant de créer le workspace. Le résultat benchmark `var/oracle-decision-v1.jsonl` reste donc inchangé.

## Tests réellement exécutés

1. Ancienne séquence shell avec `var -> outside` : écriture externe observée, reproduction positive du défaut.
2. Corps exact de `prepare_run_dir` extrait du blob candidat, testé dans un scratch isolé.
3. Le fichier de test local a été re-haché Git ; son SHA correspond au blob distant `1227924e48df5b07302cb355a877b7bda5c1deba`.
4. `bash -n` sur le helper isolé et sur le harness : exit 0.
5. Harness ciblé : 5/5 PASS :
   - création d'un répertoire de run privé en mode 0700 ;
   - chemins de run uniques ;
   - refus d'un lien symbolique vers un répertoire existant sans écriture externe ;
   - refus d'un lien symbolique pendant sans création de cible ;
   - refus d'un fichier utilisé comme répertoire ;
   - écriture `tee` dans le nouveau run-dir sans suivre un ancien lien symbolique de journal.

Le test versionné exécute aussi `bash -n "$SCRIPT_PATH"` lorsqu'il est lancé depuis le dépôt. Dans cette session, le chemin local fourni à ce contrôle était un stub contenant le corps exact du helper : **le script de réparation complet n'a pas reçu de contrôle syntaxique exécuté ici**.

## Limites, autorité et effets

- Ce résultat qualifie uniquement le helper de création du répertoire de run sur fixtures locales.
- Une course de remplacement concurrente par un processus de même UID n'a pas été qualifiée ; aucune garantie de résistance TOCTOU n'est revendiquée.
- Le script de réparation complet n'a pas été exécuté. Il contient des commandes conditionnelles `systemctl stop/start` sur le timer Quant : ne pas le lancer sans nouvelle admission OWNER.
- Aucun `systemctl`, Oracle, Quant, modèle, timer, service, processus distant, permission, droit, token, secret, STOP, déploiement ou coût n'a été modifié.
- Aucun merge, promotion ou activation. Aucun STOP levé.

**Décision :** conserver ce correctif en DEV isolé. `PARK_ORACLE_REPAIR_EXECUTION`. Revue distincte et admission OWNER nécessaires avant toute utilisation du script de réparation.
