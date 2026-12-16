# M04 — validation des ancêtres de HOME / GH_CONFIG_DIR

**Verdict:** `PASS_SCOPE_M04_PRIVATE_HOME_PARENT_CHAIN_FRAGMENT` / `PARK_MAINTAINED_PACKAGE_TESTS_PENDING_CHECKOUT` / `UNKNOWN_REAL_CALLER_PATH_REMAINS`.

## Pins

- Base main à la création : `a37961169fb697f164a7636dd8fc6c55bb8ce5f6`.
- Branche DEV : `m04/gh-config-parent-guard-dev-20261216`.
- `jarvis/github_document.py` candidate blob : `b0af82fd88e9c737f3ecbb53300bdbfd6a35e1be`.
- Nouveau test `tests/test_m04_gh_private_home_parent_guard.py` blob : `74525d64c367dea6b52050ba548ae6a1ca84f317`.
- Finding source Transverse réutilisé sans rejeu : branche `support/m04-gh-config-parent-challenge-20261216` @ `108554053fda7c0cda468cebe2cd7641c3cd6394`, reçu blob `416aad222a6af4333afb58b040d43ba15a5cfbe9`, reproducer blob `267a390ab453469a02ea207cc7ff64ac2132cab3`. Ce reçu établit que le constructeur précédent validait root/cfg mais pas leurs ancêtres ; son témoin OS séparé avait démontré le remplacement par UID 65534 sous parent 0777 non sticky et le contrôle positif sous /tmp sticky.

## Correction minimale candidate

Ajout de `_trusted_private_directory_chain(path, owner_uid)`, appelé avant la validation existante de root/cfg. Le helper vérifie le chemin absolu/résolu, chaque composant comme répertoire non-symlink, les propriétaires root ou UID courant, et refuse les ancêtres group/world-writable sauf répertoire root-owned sticky. Les exigences existantes root/cfg 0700, UID courant et config vide restent inchangées.

Deux tests maintenus sont ajoutés :
1. scratch privé sous /tmp root-owned sticky accepté ;
2. ancêtre 0777 non sticky refusé à la construction du transport.

## Tests réellement exécutés dans ce lot

- Python 3.13.5, fragment exact du helper sur le système de fichiers temporaire : 3/3 PASS — parent /tmp sticky accepté, parent 0777 non sticky refusé, ancêtre symlink refusé. `/tmp` observé root-owned, mode 01777, sticky présent.
- Python `compile()` sur le contenu exact du nouveau fichier de test et le fragment helper : deux PASS de syntaxe.
- **Non exécuté :** unittest de package, suite M04 complète, constructeur réel importé depuis checkout JARVIS, transport, Popen, CLI ou GitHub. Le conteneur ne contient que `/mnt/data/JARVIS-reference.md`, aucun checkout, `.git`, `pyproject.toml` ni source JARVIS : `BLOCK_LOCAL_CHECKOUT_ABSENT`.

## Réconciliation, limites et prochaine action

Le main a ensuite avancé à `dae4d04ce7477f09ac9bedf769cd03596c3a86c9) par un commit documentaire M01 ; le blob main `jarvis/github_document.py` reste `13b895e77c469aac565068a063cf4ee0d8c9cd27), sans le helper. Le candidat est un lot DEV isolé, sans PR, rebase, merge ou promotion.

Le helper protège contre le remplacement du chemin par un autre UID lorsque la chaîne d'ancêtres est conforme ; ce n'est pas une sandbox contre le même UID ou root, et le vrai caller path reste UNKNOWN. Aucun vrai binaire, token, credential, Popen, réseau, hôte, montage, service, permission, STOP, Oracle, Quant ou projet réel touché.

Ce lot ne ferme ni le handoff ELF complet (`PT_INTERP`, `DT_NEEDED`, `RPATH/RUNPATH`, `AUDIT/DEPAUDIT`, `FILTER/AUXILIARY`), ni le finding setuid/setgid séparé, `BLOCK_M04_SOURCE_READER_COMPATIBILITY`, T03 `NON_EXECUTED` ou T04 `BLOCK_REAL_M04_ADMISSION`.

Prochaine action : sur checkout exact autorisé, exécuter ce nouveau test et les tests maintenus de `GhReadOnlyGet`/M04, puis challenger le diff combiné avec le chemin réel du pilote. Ne pas utiliser un chemin arbitraire ni déclarer le caller path qualifié sur ce fragment.
