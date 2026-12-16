# TRANSVERSE — revue indépendante du témoin M04 setuid/setgid

Date : 2026-12-16

**Verdict :** `PASS_SCOPE_TRANSVERSE_M04_OWNER_SETID_GUARD_REVIEW` / `NO_NEW_FINDING_IN_REVIEWED_FRAGMENT` / `BLOCK_CREDENTIAL_HANDOFF` / `PARK_FULL_EXECUTABLE_AND_LOADER_CLOSURE`.

## Réconciliation et pins

- Base de cette revue : `main` @ `b06c5282e546cf0c12e9e2ca3e0f1c6eda610bf6`.
- Relecture postérieure : `main` @ `fb68907c5fe2e55491812677236d8eb3699be578`; `jarvis/owner_document.py` reste au blob `d799b845013d5b5e3c98d4a777f6da9523e5ee24`, donc la fonction examinée n'a pas changé.
- Source relue : `jarvis/owner_document.py`, fonction `_trusted_live_gh()`, lignes 134–150.
- Sujet M04 : branche `m04/owner-live-setid-guard-20261216` @ `4244b9a2a208785141e022cf44fdcc242599484b`; reçu blob `5b3d2b41531ce02b39b2d71261994aa879863ff7`, witness blob `472716a05c4af00ba73b5acff7338ced10501c03`, terminal blob `be63ad4e356f0386636ca0bb33a140e45cc3ad72`, patch blob `9226001278d5a14d568612c0d9bff09957885b4a`.
- Comparaison de cette branche au main `b06c5282e546cf0c12e9e2ca3e0f1c6eda610bf6` : 5 commits ahead / 5 behind, merge-base `e39d028587001fe3d127dddc77b7f9c504c0f224`; les cinq chemins divergents sont exclusivement sous `evidence/oracle/m04/owner-live-setid-guard-20261216/`. Aucun fichier produit ou PR n'est modifié par cette branche.
- Notre branche de revue reste evidence-only : `support/transverse-m04-setid-witness-review-20261216`, commit initial `4d475bbd1973eeed6e5ed919130b9377ee1461b1`, parent `b06c5282e546cf0c12e9e2ca3e0f1c6eda610bf6`. Recomparaison au main postérieur `fb68907c5fe2e55491812677236d8eb3699be578` : 1 commit ahead / 5 behind ; les quatre seuls chemins divergents sont les artefacts de cette revue.

## Challenge indépendant exécuté

- Script propre `review_witness.py`, dérivé de la logique exacte du blob source épinglé, sans importer ni réexécuter le witness M04.
- Environnement réellement observé : CPython `3.13.5`, UID `1000`, processus isolé ; métadonnées `stat` synthétiques via `FakePath`, sans fichier ni exécutable réel.
- Dix cas exécutés : normal `0755`, privé `0700`, écriture groupe `0775`, écriture autres `0757`, setuid `04755`, setgid `02755`, les deux `06755`, setuid `04555`, setgid `02555`, sticky seul `01755`.
- Baseline : accepte `04755` et `02755`, ce qui confirme le contre-exemple source-level initial malgré l'absence de bits `0022`.
- Prédicat proposé : 10/10 résultats attendus ; refuse les trois formes setid et les deux formes inscriptibles, accepte `0755`, `0700` et `01755`. Le contrôle sticky seul vérifie l'absence de faux positif sur `S_ISVTX`.
- Sortie : `PASS_TRANSVERSE_SETID_GUARD_REVIEW`. Script SHA-256 `35b89f9c093974487ae5d386ec52ae94561fd26a0badcd9e0edbdd66bee64819`; terminal SHA-256 `0ac1b50781f315beabaa2dc7100df53879bd001269ebb894a9bd48042ff2e529`.

## Conclusion et limites

- Le fragment proposé `info.st_mode & (stat.S_ISUID | stat.S_ISGID)` ferme le contre-exemple testé sans refuser le mode normal, le mode privé ni le bit sticky seul. Aucun nouveau défaut dans ce fragment revu.
- La sortie M04 étiquette la fonction source `134–147`, alors que la fonction épinglée couvre `134–150` ; le corps exécuté inclut bien `return gh`. C'est une erreur d'étiquette de lignes, pas un écart du prédicat testé.
- Cette revue ne qualifie pas le vrai `/usr/bin/gh`, ses octets, les flags de montage, `no_new_privs`, les métadonnées ELF ou la fermeture du chargeur ; aucun `Popen`, credential, réseau, hôte, Oracle, Quant, runtime ou service n'a été utilisé.
- Le patch M04 reste un patch proposé non appliqué. `BLOCK_CREDENTIAL_HANDOFF` reste maintenu jusqu'à la qualification de l'exécutable réel et de sa fermeture ; aucun transfert de credential ni admission M04 n'est autorisé par cette revue.
- Aucun code produit, PR, `main`, `ETAT.md`, permission, STOP, service, coût, installation, déploiement ou activation n'a été modifié. M04 conserve la propriété du code et de sa qualification.

## Artefacts

- `review_witness.py` — blob `1971c89b2b2a1177ccfc127858b7faa5e86d0e33`.
- `terminal.log` — blob `8ab334bb687ae4b007a946fa6cec99a650df3d45`.
- `SHA256SUMS` — contient les empreintes SHA-256 du script et du journal.
