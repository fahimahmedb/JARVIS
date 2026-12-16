# M01 — addendum de protection des noms de clés SSH OpenSSH modernes (DEV only)

Date : 16 décembre 2026

**Statut :** `FINDING_OPENSSH_DEFAULT_PRIVATE_KEY_NAMES_MISSING` / `PASS_SCOPE_SYNTHETIC_GITIGNORE_MODERN_KEY_CHALLENGE` / `PARK_MAIN_INTEGRATION`

## Sujet exact et lignage

- Dépôt : `fahimahmedb/JARVIS`.
- Snapshot `main` observé avant création de la branche : `f3f8aaa1a18ccf3ba9223aee825e87132dafcdc5`.
- PR #109 reste OPEN/DRAFT, branche `m01/local-secret-ignore-key-names-20261216`, HEAD exact `0f979e9d46c29e77a7cb4f785fe04c5378ad986c`, base PR #100 `d9b5b550227e3ba997a874242c3986ebff73d04b`.
- La branche isolée `m01/local-secret-ignore-modern-ssh-key-names-20261216` a été créée depuis le HEAD exact de PR #109. PR #109, PR #100 et `main` ne sont pas modifiées par ce lot.
- `.gitignore` parent blob : `4581b716cb328de4853e9114eea5d41e5fde75f6`.

## Source primaire et finding

Le dépôt upstream officiel `openssh/openssh-portable`, commit `6d728c0697204f24410d7df314298c64a1e79da7`, fichier `ssh-keygen.1` blob `ab2117590b5314c5db4bcbf6ad7936467c850f62`, document daté du 5 décembre 2026, énumère huit identités privées par défaut :

- `~/.ssh/id_ecdsa`
- `~/.ssh/id_ecdsa384_sk`
- `~/.ssh/id_ecdsa_sk`
- `~/.ssh/id_ed25519`
- `~/.ssh/id_ed25519_sk`
- `~/.ssh/id_mldsa44_ed25519`
- `~/.ssh/id_mldsa87_p384`
- `~/.ssh/id_rsa`

La même documentation précise que la clé publique est écrite avec `.pub` ajouté au nom privé. Référence : https://github.com/openssh/openssh-portable/blob/6d728c0697204f24410d7df314298c64a1e79da7/ssh-keygen.1

Le candidat PR #109 couvrait cinq de ces huit noms, mais omettait `id_ecdsa384_sk`, `id_mldsa44_ed25519` et `id_mldsa87_p384`. Le challenge synthétique a reproduit ces trois omissions sur les chemins racine et imbriqués. Aucun fichier de clé réel, secret, credential ou token n'a été lu ou créé.

## Correction minimale isolée

Trois motifs exacts ajoutés à `.gitignore` :

```gitignore
id_ecdsa384_sk
id_mldsa44_ed25519
id_mldsa87_p384
```

Nouveau blob `.gitignore` : `a8aa3a552ee2eb341aeb06ff60263c57265c449c`.

Aucun motif `.pub` n'a été ajouté ; les fichiers publics restent ajoutables.

## Test réellement exécuté

- Script : `evidence/m01/local-secret-ignore-modern-ssh-key-names-20261216/test_gitignore_modern_ssh_names.sh`, blob `d89a6ea7109c9c9ade2d109f078082c28a225f78`, SHA-256 `12439c7374d6520901d3bb3bd6fbaa636894e0eaa4e1912170d926fbb769ae2c`.
- Journal : `TEST.log`, blob `361040652d0539f46913542c537aa640a88f679c`, SHA-256 `33e6613f23e5aea1453c8aaeefbc78530a9bed95629387d1aa063be3310e8ce0`.
- Environnement : Linux 6.18.64 x86_64 ; Bash 5.2.37 ; Git 2.47.3.
- Commande exécutée : `bash /tmp/test_gitignore_modern_ssh_names.sh /tmp/candidate.gitignore`.
- Le `git hash-object` local de `/tmp/candidate.gitignore` vaut `a8aa3a552ee2eb341aeb06ff60263c57265c449c`, identique au blob GitHub du `.gitignore` publié. Le blob local du script vaut `d89a6ea7109c9c9ade2d109f078082c28a225f78`, identique au blob GitHub du script publié.
- RED sur le `.gitignore` parent exact : 10/16 identités privées ignorées, 16/16 contrôles publics non ignorés ; les six omissions attendues correspondent aux trois noms manquants dans deux emplacements.
- GREEN sur le `.gitignore` corrigé exact : 16/16 identités privées ignorées, 16/16 contrôles publics non ignorés, 0 échec.
- Total : 64/64 assertions attendues sur les deux états, huit noms, racine et sous-répertoire compris. Le contenu de chaque fixture était uniquement `synthetic-only`.

## Limites, effets et décision

- Le test vérifie les noms par `git check-ignore`, pas le contenu des fichiers ni une version d'OpenSSH installée sur Oracle.
- `.gitignore` reste une protection contre l'ajout accidentel de fichiers non suivis : elle ne retire pas les fichiers déjà suivis, ne bloque pas `git add -f`, ne scanne pas les contenus et ne couvre pas les noms arbitraires.
- Le compromis historique `*.pem`, qui ignore aussi certains certificats publics PEM, demeure inchangé.
- Aucun secret réel, clé, credential ou token n'a été manipulé. Aucun droit, paramètre de protection, workflow, service, runtime, Oracle, Quant, ressource ou STOP touché.
- Aucun merge, rebase, promotion, création de PR ou changement de `main`/PR #100/PR #109. `ETAT.md` n'est pas modifié : sa consolidation reste réservée au coordinateur.

**Décision :** conserver ce correctif sur la branche isolée. `PARK_MAIN_INTEGRATION` jusqu'à revue/rafraîchissement distinct de PR #100/#109. Aucun accès ni autorité supplémentaire accordé.
