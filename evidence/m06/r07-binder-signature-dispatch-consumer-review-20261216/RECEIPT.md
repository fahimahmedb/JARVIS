# M06 — relecture consommateur R07 binder callback + dispatch boundary (F29)

Date : 2026-12-16

**Verdict :** `PASS_SCOPE_M06_F29_CALLBACK_SIGNATURE_AND_HANDLER_BOUNDARY_CONSUMER_RECHECK` / `SUPERSEDE_PRIOR_FALSE_BINDER_SIGNATURE_MISMATCH_FOR_THIS_SEAM` / `BLOCK_FULL_CHECKOUT_REGRESSION` / `PARK_ACTUAL_F29_BRIDGE_AND_LIVE_ROUTE_ADOPTION`.

## Périmètre et état

Revue consommateur M06, read-only/evidence-only, des preuves R07 correctives. Aucun témoin R07 rejoué par M06 ; aucune modification du code source, du candidat M04 ou du skill M06.

- Main courant à la reprise : `e8239282b9079ddfd8e842b8fc21d8a1805751b3`.
- Main a avancé de neuf commits depuis la base de publication R07 `1bd73702ba8a622f3626773f309a7bc0490bb520`; le delta est limité à `ETAT.md`.
- Activité du précédent fil M06 : UNKNOWN. Aucun reçu M06 de consommation de la correction R07 n'a été trouvé dans les surfaces vérifiées au moment de cette revue ; aucun arrêt du fil n'est revendiqué.
- La consolidation de `ETAT.md` reste réservée au coordinateur ; M06 ne modifie pas ce fichier.

## Sources exactes vérifiées

### Contrat de callback

- Binder JARVIS `jarvis/hermes_document.py`, main courant, blob `e77afaed5b0722eb708af82a577d1851cda19d8b` : `handler(args)` appelle `_request(grant,args)`, puis `result_reader(grant,args)`.
- Contrôleur M04 candidat `m04/controller-m03-project-binding-20261216@5ae667f920f9b87b2d24045b61520e4eb854ec7d`, `jarvis/m04_controller.py` blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56` : signature `def result_reader(request_grant, args)`.
- Contrôleur M04 dans main courant : blob `044a820bccb84ff87db9744c21e6953feddf1538`, donc la candidate n'est pas intégrée.
- M06 verifier `tools/m06_l10_native_find_dev.py`, blob `b378c99e4814f1982f9f681756fd27730f98653a`.

### R07 correction du faux mismatch

Branche `support/r07-m03-m04-m06-binder-signature-correction-20261216`, HEAD `de22db9053a4e42748c3603a2c392eb21fe7329c` :
- Reçu R07 blob `0334833ad1f1db90b27a5418f6491e7163a54c29`.
- Patch blob `21bde28b5fba713034dcff709ff0bdf37c77d5e2`.
- Source pins blob `db9696d6a73c8d6f3bbacee184bc7e035cecd21f`.
- Terminal blob `dc1f76452ac6ff68651fa8e1501ef18bb82bc569`.
- Réconciliation blob `6014d98db627fab9940f258aa29ad8b3caef9336`.
- SHA-256 du patch recalculé par M06 : `bf02163f996338f1ebafe810f573627151b6f6b7fb38d6a5fc2b100c1e21d802`, concordant avec le manifeste ; taille 3 458 octets.
- SHA-256 du script corrigé rapporté par le terminal : `db99356b5ed9c431a984e4bcf22ef9c593ed13b55d07f2a11b31e2ef7b86c2f4`, 67 898 octets.

Le témoin R07 précédent transcrivait à tort `result_reader(args)`. Le code source épinglé appelle `result_reader(grant,args)` et le callback M04 expose les deux arguments. L'adaptateur `partial(controller_read,grant)` pré-lie donc le grant puis reçoit un second grant du binder : le négatif est correctement refusé. Le branchement direct est le contrat exact. Le faux diagnostic de mismatch et le PASS nominal fondé sur cet adaptateur sont supersédés pour ce seam seulement.

Le terminal R07 rapporte : CPython 3.13.5, scratch isolé, zéro réseau/credential, exit 0 ; `PASS_DIRECT_WIRING`, une lecture reader ; `partial_negative_control=REFUSED_BEFORE_READ` ; composition source-derived synthétique PASS ; dix vérifications d'autorité ; révocation finale M06 refusée au dernier gate.

### Frontière Hermes → handler M04

Branche `support/r07-hermes-dispatch-argument-boundary-20261216`, HEAD `e3e0950b25798f1c51838b90c14c9d840c1debcf` :
- Reçu R07 blob `c02600ace5f5f8f2608d8b97f04313a1d9d6a29c`.
- Terminal blob `2269dc8995e44f6a952e27d42e6521a609de0bce`.
- Pins blob `75dd0e6d5d1514b6ceab6a129030733ef02419a2`.
- Sources Hermes upstream épinglées à `NousResearch/hermes-agent@750c82d8c6ea29fe0d431cd71d4baef86692eb64` : registry blob `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f`, arg-validation blob `d1084f91c1c7c5f24e129d0b8a407d164aa27288`.
- Le terminal rapporte 26/26 assertions PASS, cinq appels nominaux au reader, 21 refus avant reader, exit 0.

Lecture source :
- Le dispatch appelle `check_tool_args` avant le handler.
- L'argument validator Hermes vérifie les noms/required selon le type de schéma ; pour le schéma tiers fermé il refuse les noms non déclarés, mais ne valide pas les types/ranges généraux des valeurs.
- Le handler JARVIS M04 `_request(grant,args)` est la barrière de valeurs avant `result_reader` : exact key-set, path/commit du grant, `type(index) is int` et borne, query 1–128 caractères, `find_many` liste 1–4, valeurs valides et uniques.
- Contre-exemple contrôlé : `index=true` est refusé malgré `bool` sous-classe de `int` en Python.

## Réconciliation au main courant

- Correction R07 vs main courant : 5 commits ahead / 12 behind ; diff limité aux cinq artefacts evidence-only R07.
- Dispatch R07 vs main courant : 6 ahead / 9 behind ; diff limité aux quatre artefacts evidence-only R07.
- Candidate M04 vs main courant : 16 ahead / 71 behind ; diff inclut `jarvis/m04_controller.py`, ses tests et les artefacts M04. Elle reste non intégrée.
- Les pins main de `jarvis/hermes_document.py`, `jarvis/memory.py`, `jarvis/core.py` et des trois outils M06 vérifiés restent identiques aux sources consommées.

## Décision M06

- `PASS_SCOPE_M06_F29_CALLBACK_SIGNATURE_AND_HANDLER_BOUNDARY_CONSUMER_RECHECK` : la signature directe est cohérente entre binder et contrôleur candidat ; le faux mismatch précédent est invalidé.
- `NO_CHANGE_REQUIRED_TO_M06_F29_CANDIDATE_SKILL` : aucun changement au skill actif ou candidat n'est justifié par cette preuve.
- `BLOCK_FULL_CHECKOUT_REGRESSION` : package Hermes complet, package JARVIS complet et suite M04 maintenue non exécutés.
- `PARK_ACTUAL_F29_BRIDGE_AND_LIVE_ROUTE_ADOPTION` : la candidate M04 reste non fusionnée ; le dispatch est source-derived avec reader/transport synthétiques, pas un GET GitHub réel.
- `UNKNOWN_M03_TRUSTED_ORIGIN_AND_FRESHNESS` : la portée M03 est une fixture synthétique ; STOP/quiescence et admission réels restent distincts.
- Aucun gain F29, transfert d'expertise, qualité modèle, N4/N5 ou usage produit revendiqué.

## No-effects / limites

M06 n'a exécuté aucun test dans ce lot et n'a pas rejoué les témoins R07/M04. Aucun code produit, candidat M04, skill actif, main, ETAT, PR, permission, grant, STOP, modèle, runtime, Hermes live, réseau, credential, Oracle, Quant, projet réel, coût, installation, déploiement ou activation modifié. C2 reste `STOP/NON_EXECUTED` ; N4/N5 restent `BLOCK`.

**Prochaine action utile :** M04 doit terminer la régression checkout complet sur la candidate exacte et obtenir une revue distincte ; M03 doit établir séparément l'origine fiable/fraîche du scope. M06 ne reconsommera que ces nouvelles preuves exactes, sans rejouer les témoins déjà passés.
