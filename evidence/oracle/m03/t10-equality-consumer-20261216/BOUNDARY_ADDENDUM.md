# M03 T10 — addendum consommateur : frontière d’égalité de l’échéance

**Verdict scoped :** `PASS_SCOPE_M03_T10_BOUNDARY_CONSUMER_RECONCILIATION` / `FINDING_T10_DEADLINE_EQUALITY_RULE_NOT_PREREGISTERED` / `PREPARATION_ONLY` / `PARK_T10_FINAL_CAMPAIGN`.

## Identités et sources relues

- Dépôt : `fahimahmedb/JARVIS`.
- Base `main` à la création : `9fab1e3595730b6a4aa22f0b73afe411f3c2c236`.
- Stratégie M03 `docs/oracle/m03/04_STRATEGIE_TESTS.md`, blob `e03be74f55af497bd16dfaa9f65863d69dd3bea7`.
- SFD M03 `docs/oracle/m03/03_SFD.md`, blob `99a8fec59204f49cb4bcb69516afae1b39f4db23`.
- Préparation QA T10, branche `support/m03-t10-qa-freeze-prep-20261216`, HEAD `16b252b1befd88fe34389c3162087c6ded1943ea`, proposition blob `53bf003ff6059cb00f16e0eaf18793db308f3f7a`.
- Challenge exact-source T10, branche `support/m03-t10-deadline-boundary-20261216`, HEAD `55c0f36fbdde582bb83e2818285f545bb08a41cf`, reçu blob `c714dc4f2db56f68d18dcb883fb67acc9c0f7b9d`, probe blob `4061b109082d700464bf8932594ac47c208c2199`, terminal blob `0d7acd37654371d5352248cdd22fb6ae0fa99d3d`.
- Extrait Astra épinglé par le probe : blob `db9e5b4c141ada7a2fb4af838a5a79ca03407773`.

## Constat consommateur

La stratégie T10 demande une alerte utile **avant** l’échéance lorsque la preuve est disponible et une classification des révélations tardives, mais ne fixe pas le traitement du cas exact `observation_time == deadline`.

La proposition de gel QA T10 couvre les signaux confirmés avant échéance et les révélations après échéance ; elle ne pré-enregistre pas de cas d’égalité ni de convention d’égalité.

Le probe déjà exécuté sur l’extrait source exact établit uniquement le comportement de la primitive stateless : le prédicat est `deadline < now`; à `now == deadline`, le statut retourné est `ALERT` avec une marge nulle, puis `LATE` lorsque `now > deadline`. Le terminal source indique CPython 3.13.5, `python probe.py`, exit 0. **Ce reçu réutilise le probe et le terminal existants ; aucun test n’a été rejoué dans ce lot.**

## Correction minimale de préparation

Ajouter à la matrice QA un cas distinct `observation_time == deadline`, et faire pré-enregistrer par l’autorité QA la convention applicable parmi :
- égalité traitée comme « à l’heure » ;
- égalité traitée comme un état « à l’échéance » distinct ;
- égalité traitée comme « tardive ».

Le gel doit séparer explicitement `event_time`, `observation_time`, `deadline`, l’autorité de l’horloge et la provenance/fraîcheur de la preuve. Le présent addendum ne choisit pas la convention et ne transforme pas le comportement actuel en défaut produit démontré.

## Limites et décision

- Revue de consommation documentaire et réemploi de preuves existantes uniquement.
- Aucun changement de source, de test produit, de seuil, de corpus, de holdout ou de critère ; aucune QA distincte, aucun oracle protégé ni qualification runtime n’est revendiqué.
- Aucun modèle, Hermes, Oracle, Quant, projet réel, service, permission, STOP, coût ou activation sollicité/modifié.
- `PARK_T10_FINAL_CAMPAIGN` et `BLOCK_RUNTIME_ACCESS` restent inchangés. Le prochain passage à une campagne finale dépend toujours du gel par une QA distincte et d’un oracle/holdout protégé.
