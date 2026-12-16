# M01 — garde des parents remplaçables pour les journaux de réparation

Date : 16 décembre 2026

**Statut :** `PASS_SCOPE_M01_REPAIR_LOG_PARENT_MODE_GUARD` / `PARK_ORACLE_REPAIR_EXECUTION`

## Sujet exact et preuve d'origine

- Dépôt : `fahimahmedb/JARVIS`.
- Main observé pendant la reprise : `f0c27834ae63bc7f685e2bde8942ed03d61c0b6e`.
- PR #105 : `OPEN/DRAFT`, non fusionnée, `mergeable=false`, branche productrice `m01/oracle-repair-log-isolation-20261216` à `314c0503f2227571432f6c7f342ab8c9efc0fd82`.
- Script candidat PR #105 avant challenge : blob `298ec2175a0d3b7aa926d9f57f80079af1cca40c`.
- Finding racine : issue #21, commentaire [#7755912661](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7755912661).
- Supplément cross-UID : [#7756014282](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7756014282). Le correctif Transverse [#7756190929](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7756190929) précise que ce supplément n'est pas un finding indépendant : même cause racine, parent remplaçable.

Le finding démontre qu'un parent `var` en mode `0777` sans sticky permet à un UID étranger de renommer le run-dir `0700`, puis de substituer le chemin utilisé par `tee`. Le supplément reproduit le même mécanisme avec un parent `0770` partagé par groupe et montre une conséquence plus précise : le lien de journal peut viser un fichier témoin `0600` appartenant au consommateur. Ces reproductions Transverse sont réutilisées sans rejeu.

## Correction minimale candidate

Branche isolée : `m01/oracle-repair-log-parent-guard-20261216`, créée depuis le HEAD exact PR #105 `314c0503f2227571432f6c7f342ab8c9efc0fd82`.

- Script candidat : `deploy/oracle_m01_repair.sh`, blob `91d787f4657f43a09476ab83790abce4838fc738`.
- Harness de régression enrichi : `tests/test_m01_repair_log_paths.sh`, blob `2f07006cd81a93aef3eb8a63e71c7680905a41f5`.
- Journal : `evidence/m01/oracle-repair-log-parent-guard-20261216/TEST.log`, blob `7ab6446743f20d90a75b0fe39f2ce1caa5ac654b`.

Le helper `directory_is_not_writable_by_others` vérifie le mode du répertoire avec `stat -c %a` et refuse les bits d'écriture groupe/autres (`0022`). `prepare_run_dir` vérifie le parent immédiat et le répertoire de base avant `mktemp -d`. Les modes group/world-writable sont refusés, sticky bit présent ou non. Le run-dir reste créé par `mktemp -d` en mode privé sous l'`umask 077` existante.

Aucune modification de propriétaire, ACL, mode ou permission n'est appliquée à un répertoire existant.

## Vérification réellement exécutée

En scratch local uniquement (Linux 6.18.64 x86_64, UID 0, Bash 5.2.37, GNU coreutils 9.7) :

- Parent et base privés : création du run-dir en mode `0700`, PASS.
- Base `0777` sans sticky : refus avant création du run-dir, PASS.
- Parent immédiat `0777` avec base privée : refus avant création du run-dir, PASS.
- Parent immédiat `0770` (écriture groupe) avec base privée : refus avant création du run-dir, PASS.
- Syntaxe du helper scratch : `bash -n`, PASS.
- Syntaxe d'une copie locale du harness actualisé : `bash -n`, PASS.

Résultat : 4/4 assertions fonctionnelles nouvelles et 2/2 contrôles syntaxiques. Les cinq anciens cas PR #105 ne sont pas rejoués. Le harness complet n'a pas été exécuté.

## Limites et autorité

- Le mode, le propriétaire et les ACL du `var` Oracle ne sont pas observés ; état hôte UNKNOWN.
- Garde limitée au parent immédiat et au mode effectif exposé par `stat` ; elle ne constitue pas une qualification complète de la chaîne de répertoires ou de tous les ACL.
- Les courses TOCTOU impliquant le même UID ou un propriétaire autorisé qui change les permissions après le contrôle restent non qualifiées.
- Le script de réparation complet n'a été ni exécuté ni syntaxiquement qualifié en entier.
- Le script contient toujours des commandes conditionnelles de stop/start du timer Quant et d'autres opérations modèle/benchmark. Ne pas l'exécuter sans nouvelle admission OWNER.
- Aucun `systemctl`, `systemd-analyze`, hôte Oracle, modèle, timer, service, processus distant, token, credential, droit, permission, STOP, coût, installation, déploiement ou activation n'a été touché.
- PR #105 et `main` sont inchangés. Cette branche candidate n'est ni une intégration, ni une promotion, ni une activation ; aucun rebase ou merge n'a été effectué.

**Décision :** `PASS_SCOPE_M01_REPAIR_LOG_PARENT_MODE_GUARD` sur fixtures synthétiques uniquement ; `PARK_ORACLE_REPAIR_EXECUTION`. Conserver les STOP et l'interdiction OWNER de réactivation Quant.
