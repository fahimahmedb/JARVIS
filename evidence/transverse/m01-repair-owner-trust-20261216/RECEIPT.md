# Transverse — addendum de confiance propriétaire au garde M01R

Date : 16 décembre 2026

**Verdict :** `PASS_SCOPE_M01_PRIVILEGED_OWNER_MISMATCH_REPRODUCTION` / `FINDING_MODE_ONLY_GUARD_ACCEPTS_FOREIGN_OWNER_BASE_WHEN_CALLER_PRIVILEGED` / `BLOCK_OWNER_TRUST_CLOSURE_IF_PRIVILEGED_CALLER` / `PARK_ORACLE_REPAIR_EXECUTION`.

**Classification :** complément du finding existant sur le parent remplaçable (#7755912661, réconciliation #7755966687). Ce test démontre une autre condition de contournement du nouveau garde, mais pas une seconde cause racine indépendante.

## Sources exactes

- Main lu avant publication : `ff0c245efc52ba186ef590180c3d8ddd8d38bea1`, tree `f91d105c05f8fddf8f5637918b0885cbfbaa51cb`.
- PR #105 : OPEN/DRAFT, HEAD `314c0503f2227571432f6c7f342ab8c9efc0fd82`.
- Candidat M01 isolé : branche `m01/oracle-repair-log-parent-guard-20261216`, HEAD `67d683e3e79b0b8c4e3b4e2c2638955867cab00a`, basé sur le HEAD exact de PR #105.
- Script examiné : `deploy/oracle_m01_repair.sh`, blob `91d787f4657f43a09476ab83790abce4838fc738`.
- Harness candidat : `tests/test_m01_repair_log_paths.sh`, blob `2f07006cd81a93aef3eb8a63e71c7680905a41f5`.
- Reçu M01 relu : blob `ed21a92ff1f510b4602b177de1a34cf781ff4dc5`.
- Le compare candidat M01 / main au relevé : 16 commits ahead / 23 behind, merge-base `ba0e05b868fd31e590a2e0458db3c1aee9e4152f`. Aucun rebase/merge demandé ou effectué.

## Question discriminante

Le nouveau helper `directory_is_not_writable_by_others` vérifie uniquement les bits groupe/autres `0022`. Il ne vérifie ni le propriétaire du répertoire ni l'identité effective de l'appelant.

Un propriétaire étranger conserve le droit de modifier les entrées de son répertoire en mode `0755`. Un appelant privilégié peut, lui, créer le run-dir dans ce même répertoire. Le contrôle par mode seul peut donc accepter un parent remplaçable.

## Test réellement exécuté

Le reproducer versionné reprend exactement les fonctions `directory_is_not_writable_by_others` et `prepare_run_dir` du blob source ci-dessus. Il n'exécute pas le script de réparation complet.

Environnement : Linux 6.18.64 x86_64, UID appelant 0, Bash 5.2.37, GNU coreutils 9.7, `runuser`, compte synthétique `nobody` UID/GID 65534.

1. Créer un dépôt scratch possédé par l'appelant et un `var` possédé par UID 65534, mode `0755`.
2. Appeler `prepare_run_dir var` sous UID 0 : le garde accepte, `mktemp` crée un run-dir possédé par root en mode `0700`.
3. Sous UID 65534, renommer l'entrée du run-dir et la remplacer par un symlink vers un répertoire scratch externe.
4. Écrire via le chemin exact de journal `tee "$RUN_DIR/oracle-m01r-stage.log"` : le contenu synthétique est retrouvé dans la cible externe.
5. Contrôle : avec un `var` de même mode `0755` mais possédé par l'appelant root, UID 65534 ne peut pas renommer le run-dir.

Résultat terminal : contre-exemple PASS, contrôle négatif PASS, reproducer exit 0. `bash -n reproducer.sh` : exit 0. Le SHA-256 du reproducer et du terminal est consigné dans `SOURCE_PINS.json`.

Un premier brouillon du banc n'a pas atteint les assertions, car le parent du répertoire de contrôle n'était pas créé ; le setup a été corrigé avant le run final. Aucun échec d'assertion du candidat n'a été masqué.

## Interprétation et limites

- **Fait démontré :** le garde de mode seul accepte un `var` étranger `0755` quand l'appelant est privilégié ; son propriétaire peut remplacer le chemin du run-dir et rediriger l'écriture de `tee`.
- **Contre-exemple de portée :** ce scénario dépend d'un appelant UID 0 ou disposant d'un privilège équivalent de contournement DAC. Avec un appelant non privilégié sans droits d'écriture sur le répertoire étranger, la création du run-dir échoue ; ce contrôle n'établit donc pas une exploitation pour tout UID.
- **Inconnues réelles :** identité d'exécution du script sur Oracle ; propriétaire/mode/ACL de `$PWD`, `var`, `$STAGE` et de leurs ancêtres ; capacités effectives du processus. Le code candidat ne fixe ni ne vérifie l'UID d'exécution ou le propriétaire attendu.
- **Aucune exposition réelle n'est affirmée.** Aucun credential, hôte Oracle, modèle, timer, service, systemd, Quant, processus distant ou projet réel utilisé.

## Handoff minimal à M01

Avant de considérer le garde suffisant, établir dans un contexte déjà admis l'UID effectif prévu et les propriétaires attendus des répertoires utilisés. Si un appelant privilégié est possible, le garde doit aussi vérifier la confiance du propriétaire (et pas seulement les bits `0022`) ou ancrer la création/ouverture sur un descripteur de répertoire sûr. Ajouter le cas de régression « propriétaire étranger, mode `0755`, appelant privilégié ».

M01 conserve le script, le correctif, l'intégration et la qualification. Aucun code M01, PR #105, main, ETAT, permission, STOP, service, Quant ou runtime modifié par ce challenge. La décision reste `PARK_ORACLE_REPAIR_EXECUTION`.


## Correction de publication

Le premier commit de cette branche a publié un `reproducer.sh` tronqué lors du transfert du contenu ; ce blob initial `8408e5bba2771b885bb3a1639874ca661bae8762` est supersédé et ne doit pas être exécuté. Le journal initial est également supersédé. La version finale du reproducer a été réexécutée localement, puis relue depuis GitHub : blob `89e8747090014d80dd129c58d99df02097b447f2`, SHA-256 `9ebed5af41434322911d478063afc6094c49b3f083425fb14c02d41ea25ab17d`. Le terminal final relu est blob `ca86f9d389e3d271c73b87ccf8a2d439e350657a`, SHA-256 `7c550cace56a00fc76cc2f41c3810d9ad101ab1a77edde9661c52dd600d231f6`. Le HEAD courant de la branche est la seule référence de handoff ; aucun résultat n'est attribué aux blobs supersédés.
