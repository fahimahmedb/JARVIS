# M01 — challenge de confiance du propriétaire du parent

Date : 16 décembre 2026

**Verdict :** `PASS_SCOPE_M01_PARENT_OWNER_BYPASS_REPRODUCED` / `FINDING_UNTRUSTED_PARENT_OWNER_CAN_REPLACE_RUN_PATH` / `BLOCK_PARENT_TRUST_GUARANTEE` / `PARK_ORACLE_REPAIR_EXECUTION`.

## Sujet exact et identité

- Dépôt : `fahimahmedb/JARVIS`.
- Main observé : `ff0c245efc52ba186ef590180c3d8ddd8d38bea1`.
- PR #105 : `OPEN/DRAFT`, HEAD `314c0503f2227571432f6c7f342ab8c9efc0fd82`, non fusionnée.
- Branche candidate M01 : `m01/oracle-repair-log-parent-guard-20261216`, HEAD `67d683e3e79b0b8c4e3b4e2c2638955867cab00a`.
- Compare candidat/main : 16 ahead / 23 behind, merge-base `ba0e05b868fd31e590a2e0458db3c1aee9e4152f`; aucune intégration ou rebase.
- Script candidat : `deploy/oracle_m01_repair.sh`, blob `91d787f4657f43a09476ab83790abce4838fc738`.
- Harness candidat : `tests/test_m01_repair_log_paths.sh`, blob `2f07006cd81a93aef3eb8a63e71c7680905a41f5`.
- Reçu M01 : `evidence/m01/oracle-repair-log-parent-guard-20261216/RECEIPT.md`, blob `ed21a92ff1f510b4602b177de1a34cf781ff4dc5`.
- Base du correctif : HEAD exact PR #105 `314c0503f2227571432f6c7f342ab8c9efc0fd82`.

## Preuves réellement exécutées

En scratch local isolé, Linux 6.18.64 x86_64, GNU Bash 5.2.37, runner UID 0 ; deux identités synthétiques non privilégiées UID 1000 et UID 1001.

1. Le helper exact extrait du blob candidat a été copié dans `source-helper.sh`. SHA-256 de cette copie : `2fc3b106cf12964ff322dfa1169c8164cbb06f891d1ee50447f11fd03c09e01b`.
2. Le harness exact de M01 a été exécuté ; son Git blob local `2f07006cd81a93aef3eb8a63e71c7680905a41f5` correspond au blob distant. Les huit cas versionnés passent : répertoire privé/unique, base 0777, parent 0777, parent 0770, symlink, dangling symlink, base non-répertoire et ancien symlink de journal. `bash -n` du helper et du harness : exit 0.
3. Contre-exemple supplémentaire exécuté : parent détenu par UID 1001 en mode 0755 ; base `var` détenue par UID 1000 en mode 0700. Le helper candidat, exécuté sous UID 1000, accepte le parent et crée le run-dir. Le propriétaire UID 1001 peut ensuite passer le parent en 0777, renommer `var`, substituer un lien symbolique et planter un répertoire portant le même nom de run. Une écriture ultérieure de UID 1000 via le chemin retourné est observée dans la destination substituée : `FINDING_REPRODUCED_UNTRUSTED_PARENT_OWNER_CAN_REPLACE_RUN_PATH`.
4. Probe de correction minimale en scratch uniquement : une variante vérifiant un propriétaire explicitement approuvé (EUID courant ou root dans ce probe) avant le mode passe avec parent UID 1000 et refuse parent UID 1001. Ce fichier est une illustration de contrôle, pas un patch M01 ni une politique d'owner définitivement décidée.

Journal terminal complet : `terminal.log`.

## Analyse

Le candidat bloque correctement les bits d'écriture groupe/autres, mais le test `(mode & 0022) == 0` ne vérifie pas l'identité du propriétaire. Un propriétaire non approuvé conserve le droit de changer le mode de son propre parent et de remplacer l'entrée `var`, même lorsque ce parent est initialement en 0755. Le run-dir privé et son nom aléatoire ne suffisent donc pas à protéger le chemin si le propriétaire du parent n'est pas de confiance.

Ce résultat établit une possibilité dans le code candidat et une reproduction synthétique cross-UID. Il **ne démontre pas** que le parent Oracle réel présente cette configuration : propriétaire, mode et ACL du chemin Oracle restent UNKNOWN.

## Correction minimale proposée

Avant d'accepter le parent, vérifier son propriétaire contre une allowlist explicite des identités réellement de confiance pour cette exécution, puis conserver le contrôle des bits de mode. N'inclure root que si root fait effectivement partie de la frontière de confiance de ce chemin. Vérifier également l'owner du répertoire de base ; garder le refus fail-closed. Le risque TOCTOU d'un processus de même UID et les ACL/ancêtres non observés restent distincts et non qualifiés.

## Limites et effets

- Le script de réparation complet n'a pas été exécuté ni syntaxiquement qualifié en entier.
- Aucun hôte Oracle, `systemctl`, systemd, Quant, modèle, timer, service, réseau, credential, secret, permission, STOP, coût, installation, déploiement ou activation n'a été touché.
- Aucun changement sur PR #105, la branche M01, `main` ou `ETAT.md`. Aucune intégration, promotion ou approbation produit.
- `PARK_ORACLE_REPAIR_EXECUTION` demeure ; ne pas lancer le script de réparation sans admission OWNER.

**Suite :** transmettre le finding à M01 pour correction minimale ou disposition explicite ; re-review uniquement sur un nouveau blob exact.