# M04 — consommateur du bail M03 déjà acquis

**Verdict :** `PASS_SCOPE_M04_SINGLE_CLAIM_CONSUMER_CONTRACT_4_OF_4` / `NO_CHANGE_REQUIRED_ADAPTER_LOGIC` / `DOCSTRING_CORRECTED` / `BLOCK_M03_CYCLE_CALLSITE_INTEGRATION`.

## Pins

- Base candidate M04 : `04d7a8be4997b21ea7089a701b9daa876bc66405` (`m04/controller-owned-registry-cas-composition-20261216`).
- Source M04 avant correction : `jarvis/m04_controller.py` blob `066ddd668232ce908fad63fd4a716c544bed9034`.
- Source M04 après correction : blob `de0d668b85daef6db8ce9d16c974874a0a70fe00`.
- Source M03 LeaseScope : branche `m03/lease-backed-scope-producer-dev-20261216` @ `73450f14da91adb7702b5e2f5f8009498d220235`, `jarvis/core.py` blob `8d94f837c7c40f39e9478fda6715012883c5c6fe`.
- Source M03 Supervisor : branche `m03/lease-backed-supervisor-bridge-dev-20261216` @ `5265c8c3e520ba7b9d5639aeebe05503b97afee4`, `jarvis/supervisor.py` blob `1abc6f00e0433c47b7ce999c20a2a374989b14cb`.
- R07 challenge indépendant : branche `support/r07-supervisor-m04-source-slice-composition-20261216` @ `9470b00fe6d8717d674b31036806b296b2aab013`. Le challenge refuse les mauvais projets/Stores et les callbacks non liés.
- Proposition M03 consommée : commentaire GitHub `7758979936`.

## Correction minimale

Le code M04 recevait déjà un tuple `(lease, is_running)` et ne faisait aucun `Store.claim`, `renew` ou `finish`. Le docstring précédent prescrivait cependant `supervisor.claim_document_scope(grant)`, méthode du candidat M03 qui réalise un nouveau `Store.claim`. Cela pouvait conduire à un double claim si elle était appelée depuis un cycle qui détenait déjà un bail.

Le docstring indique maintenant que M04 consomme le bail déjà acquis, avec le callback exact obtenu depuis `Store.scope_for_lease(lease, expected_project=grant.project)`. Le caller conserve le même bail pour son cycle de renouvellement/finalisation. **Aucune logique d'exécution n'a changé.** Aucun fichier M03 n'a été modifié.

## Test exécuté

- Witness local effectivement exécuté : `/mnt/data/m04-single-claim-consumer-witness.py`, 9 107 octets, SHA-256 `1b6028ae8ecc94e82b86576fa10969ee8d721613cbca0007489a40b8b752ff27`, exit 0.
- Fichier témoin commité : `witness.py`, blob Git `af35279256fd414004ed34229b8d5eb87dd75313`. Il est une copie source-dérivée équivalente, mais **n'est pas byte-identique** au fichier local exécuté ; ne pas lui attribuer le SHA-256 local ni le présenter comme l'artefact exact du run.
- Les deux versions embarquent les mêmes extraits M03/M04, identifiés par leurs SHA-256 consignés ci-dessous. Le terminal commité correspond à la sortie du témoin local exécuté.
- Terminal : `terminal.log`, blob Git `d5db3ea8232b84204d18c63246ea9ca159ccd350`.
- CPython 3.13.5, exécution isolée `python -I -S -B /mnt/data/m04-single-claim-consumer-witness.py`, exit 0. Le fichier `witness.py` commité n'a pas été exécuté byte-for-byte.
- Extraits source exécutés : M03 `LeaseScope` SHA-256 `73a54e03f1ee392be718dfcf86bc8e571e70fd0151f350d57691da99bffd72b8` ; M04 adapter corrigé SHA-256 `b9575beb738ab540fb61169679ced1892aa2a71e68f6441517423a6b597b6f74`.
- Résultat **4/4** : bail préexistant accepté ; aucun second claim, renew ou finish ; mauvais projet refusé ; mauvais Store refusé ; lambda caller-owned refusée avant le binder.
- Le binder est simulé et le Store est un fixture. Ce n'est pas un test package, SQLite, Hermes natif ou Supervisor.cycle.

## Limites / suite

- Le main ne contient toujours pas le type M03 `LeaseScope` ni le callsite réel dans `Supervisor.cycle()`. Le candidat M03 reste séparé.
- Le helper M03 `Supervisor.claim_document_scope(grant)` ne doit pas être invoqué dans le cycle existant s'il déclenche un deuxième `Store.claim`. Le callsite M03 doit dériver le scope du bail déjà créé et transmettre `(lease, scope.is_running)` à M04.
- L'origine de requête, `objective_version`, provenance du grant, runtime SQLite/Hermes, modèle de thread admis et régression package restent non qualifiés.
- La correction est sur une branche candidate séparée ; aucun PR, rebase, merge ou promotion. Le checkout local JARVIS reste absent.

`C2=STOP/NON_EXECUTED`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, N4/N5 `BLOCK` inchangés. Aucun vrai token, transport réseau, Oracle, Quant, projet réel, service, permission, coût, activation ou STOP n'a été utilisé/modifié.
