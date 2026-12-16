# M01 — revue transverse indépendante du garde de confiance du parent

Date : 16 décembre 2026

**Verdict :** `PASS_SCOPE_M01_PARENT_TRUST_GUARD_INDEPENDENT_REVIEW` / `NO_NEW_FINDING_IN_REVIEWED_HELPER` / `PARK_ORACLE_REPAIR_EXECUTION`.

## Identités vérifiées

- Main au début de cette revue : `cdb380437c373daea4896c822f0574681f5c49ec`.
- PR #105 : `OPEN/DRAFT`, HEAD `314c0503f2227571432f6c7f342ab8c9efc0fd82`, non fusionnée.
- Branche candidate M01 : `m01/oracle-repair-parent-trust-20261216`, HEAD `0a3a9d3281c98d08a4f702452638f6dbff1ae06f`, 12 commits ahead / 0 behind du HEAD PR #105.
- Source candidate : `deploy/oracle_m01_repair.sh`, blob `cfdbb0ccec6bb735aeefd1609da2814c05a949ed`.
- Harness candidate : `tests/test_m01_repair_log_paths.sh`, blob `c59add1b6bc4a37320b1566fc678880be9116269`.
- Reçu M01 : `evidence/m01/oracle-repair-parent-trust-20261216/RECEIPT.md`, blob `102927c76ced2842afd01b684df8896601f4efb9`.
- Journal M01 : `evidence/m01/oracle-repair-parent-trust-20261216/terminal.log`, blob `fcc899af11e43a0c6b28d917177ce098b6782013`.

Le finding du parent étranger 0755 a déjà été consolidé par M01 dans main au commit `488a80de47675f3c0417a439c7649a3936df4e3b`. Cette revue ne republie pas ce finding ; elle challenge un angle ACL distinct du nouveau helper.

## Challenge du code

Lecture du helper exact épinglé dans le blob source :

1. Le helper n'accepte que le nom de base littéral `var`.
2. Le parent courant doit appartenir à root ou à l'EUID courant.
3. Si le parent est inscriptible par groupe/autres, le sticky bit est exigé.
4. Le répertoire `var` doit être un vrai répertoire détenu par l'EUID, sans bits d'écriture groupe/autres.
5. Le run-dir est créé par `mktemp -d` sous l'`umask 077`.

Le reçu M01 rapporte 15/15 cas PASS, dont parent étranger 0755 refusé, parent sticky root accepté, parent sticky étranger refusé, ACL d'accès et ACL par défaut héritée du parent. Ce lot réutilise ce résultat sans rejouer les 15 cas.

## Test indépendant additionnel réellement exécuté

Cas non isolé par le reçu précédent : un répertoire `var` **déjà existant** possède une ACL par défaut accordant `rwx` à l'UID 1001. Le helper est exécuté sous UID 1000, avec parent et base détenus par UID 1000 ; il crée le run-dir.

Résultat observé sur Linux 6.18.64 x86_64 / Bash 5.2.37 :

- parent : UID 1000, mode 0755 ;
- base `var` : UID 1000, mode 0700, ACL par défaut nommée UID 1001 ;
- run-dir : UID 1000, mode 0700 ;
- UID 1001 ne peut ni traverser ni écrire dans le run-dir ;
- `PASS_EXISTING_VAR_DEFAULT_ACL_MASKED_BY_MKTEMP_MODE_0700`.

Le test est disponible dans `test-existing-var-default-acl.sh`. Le helper local extrait a SHA-256 `02aa3fdd676754d3409879c1834629411d79a9dcfeac51072e7387d9bf3bbcca`. Le terminal complet est `terminal.log`.

## Conclusion et limites

Aucun nouveau contournement du helper n'a été reproduit dans le périmètre de ce challenge. Le mode 0700 de `mktemp` masque également l'ACL par défaut d'un `var` préexistant dans ce test synthétique.

Cela ne qualifie pas :
- le propriétaire, le mode ou les ACL du parent Oracle réel, toujours UNKNOWN ;
- les courses TOCTOU d'un processus de même UID ;
- le script de réparation complet, qui n'a été ni exécuté ni syntaxiquement qualifié en entier.

Aucun changement sur le code M01, la branche M01, PR #105, main ou ETAT.md. Aucun Oracle, systemd, Quant, modèle, service, réseau, credential, permission, STOP, coût, installation, déploiement ou activation touché. Aucun merge, promotion ou approbation produit.

**Décision :** conserver le candidat en DEV isolé. `PARK_ORACLE_REPAIR_EXECUTION` demeure jusqu'à la preuve des métadonnées du parent Oracle réel et à l'admission OWNER applicable.