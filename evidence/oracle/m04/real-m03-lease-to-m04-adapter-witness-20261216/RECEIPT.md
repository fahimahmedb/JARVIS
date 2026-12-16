# M04 — composition synthétique M03 LeaseScope → contrôleur M04

Date : 16 décembre 2026

**Verdict :** `PASS_SCOPE_M04_REAL_M03_STORE_SUPERVISOR_TO_M04_ADAPTER_SYNTHETIC_5_OF_5` + `PASS_SCOPE_M04_CONTROLLER_SCOPE_MAINTAINED_TESTS_11_OF_11` / `PARK_SUPERVISOR_CYCLE_NATIVE_BINDER_AND_PACKAGE_INTEGRATION` / `NO_PROMOTION`.

## Sources exactes

- M03 candidat : `m03/lease-backed-supervisor-bridge-dev-20261216` @ `5265c8c3e520ba7b9d5639aeebe05503b97afee4`. Comparaison au main `92d945d4f6153dcd3bdb30db10a28ef6f94c3106` : 23 ahead / 99 behind, merge-base `b9c46a2903f9486bf77e11f99ee4ca429df0eeb8`.
- M04 candidat : `m04/controller-owned-registry-cas-composition-20261216` @ `04d7a8be4997b21ea7089a701b9daa876bc66405`. Comparaison au même main : 30 ahead / 62 behind, merge-base `a40c9a76508f0b7defc8661a3606370dad1afe4b`.
- Aucun rebase, merge ou promotion de ces deux candidats.
- Blobs réellement assemblés et rehashés sur Mac :
  - `jarvis/__init__.py` main : `0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51`.
  - `jarvis/core.py` M03 : `8d94f837c7c40f39e9478fda6715012883c5c6fe`.
  - `jarvis/supervisor.py` M03 : `1abc6f00e0433c47b7ce999c20a2a374989b14cb`.
  - `jarvis/memory.py` : `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.
  - `jarvis/model.py` : `7bb5dae15b35432b3efdf552f57cdeb5cb0722b4`.
  - `jarvis/github_document.py` main : `13b895e77c469aac565068a063cf4ee0d8c9cd27`.
  - `jarvis/hermes_document.py` M04/M06 binder candidate : `c23e7d688a330862a7617a2e52765e6b1a83c19a`.
  - `jarvis/m04_controller.py` M04 : `066ddd668232ce908fad63fd4a716c544bed9034`.
- Les huit identités obtenues par `git hash-object` sur les fichiers du scratch concordent exactement avec les blobs attendus.

## Exécutions réelles

Machine : `MacBook-Air.lan`, macOS 12.7.6 / Darwin 21.6.0 x86_64, Python 3.13.7, Git 2.37.1.

### 1. Tests maintenus M04

Commande : `python3 -S -m unittest discover -s tests -p 'test_m04_*scope*.py' -v`.

- 11/11 PASS, 0 échec/erreur/skip, exit 0, 0.009 s.
- 4 tests de cycle de vie du scope privé ; 7 tests de l'adaptateur callback/bail.
- Contre-épreuves : callback d'un autre Store, lambda caller-owned, projet erroné, génération mutée, claim absent et type LeaseScope absent.
- Ces tests emploient des fixtures `LeaseScopeFixture` et un binder simulé ; ils ne prouvent pas à eux seuls le raccord au vrai Store M03.

### 2. Witness de composition avec les implémentations M03 réelles du candidat

Commande : `python3 -S witness.py`, PID 98598, exit 0, 1.080 s.

- Le witness crée un dépôt Git local synthétique `alpha`, un manifeste et un fichier ; `GitMemory.snapshot()` lit le commit/blob exact.
- Il crée une vraie instance SQLite `Store` depuis le candidat M03, une instance `Supervisor` avec `DeterministicBackend`, puis exécute `admit_next()` et `claim_document_scope(grant)`.
- Le claim réel renvoie le dict lease et le callback lié à l'instance exacte `LeaseScope`. Le test vérifie type exact, identité du Store, projet, task_id, owner, génération et fonction liée.
- L'adaptateur M04 réel `guarded_native_document_controller_from_claim` accepte ce claim. Un grant du projet `beta` est refusé avant le binder.
- Le contexte M04 réel crée un scope temporaire privé mode `0700`. Après STOP projet, le callback devient faux ; après RESUME, l'ancien bail reste faux et le latch M04 ne se réarme pas. Le lecteur échappé refuse `DOCUMENT_REVOKED`. Le scope temporaire est nettoyé.
- Résultat : **5/5 PASS** : claim réel, identité exacte du LeaseScope, refus projet croisé avant binder, révocation STOP persistante après RESUME, refus du lecteur échappé et nettoyage du scope.

## Limites et challenge

- Le witness utilise le vrai code candidat M03 Store/SQLite, GitMemory, Supervisor et LeaseScope ainsi que le vrai adaptateur M04. Il appelle directement `admit_next()` et `claim_document_scope()` ; il **n'appelle pas** `Supervisor.cycle()`. Le câblage du cycle reste absent/non démontré.
- Le transport `GhReadOnlyGet`, le lecteur `GitHubDocumentReader` et le binder natif Hermes sont simulés. Aucun vrai binaire `gh`, token, réseau, modèle, registre Hermes natif, projet externe, Oracle ou Quant.
- Le binder simulé vérifie l'entrée et le scope, mais ne prouve pas l'enregistrement/usage réel d'un outil Hermes.
- Le `hermes_document.py` testé est le blob candidat `c23e7d...`, différent du blob main courant `e77afa...`. La composition n'est donc pas celle du main courant.
- Les deux branches sources sont fortement divergentes du main et non intégrées. Les 11/11 tests maintenus et le witness 5/5 ne valent pas régression package complète, admission, activation ou qualification runtime.
- Le témoin antérieur M04 rapporté 25/25 et signalé par M06 avec mismatch SHA n'est ni rejoué ni déclaré réparé ; le présent witness est un nouvel artefact exact et autonome.
- `runtime_admitted=False` reste. Pas de credential réel ni transfert.
- `Supervisor.cycle` sans appel à `claim_document_scope`, binder Hermes réel, origine de requête et `objective_version` restent non qualifiés. `C2 STOP`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, N4/N5 `BLOCK` inchangés.

## Artefacts et décision

- [Witness reproductible](witness.py), blob `b1b7722c2c782e42948c18c10fd6c202da677da0`, SHA-256 `e7be73cc27127696a59e163441ee3868c2fdf0303ac8d7d1a8b98167e68f6d9e`.
- [Terminal witness](terminal.log), blob `b02710156dab6d14b5841676562bad1b193fd9df`, SHA-256 `9cfc602a5d5f0fbf520b23641ea75befd8218e97e50cf56152805c7dca919461`.
- [Tests maintenus 11/11](controller-scope-tests.log), blob `d2c825db69ef8b94b44cb61558c2de60e39656c3`, SHA-256 `1c688e42b967e50139b774967dc62fdd39091738a1046f1fca98ab9175ddba0d`.
- Manifeste [SHA256SUMS](SHA256SUMS), blob `805f98759522937d9df409f98d5834b137c61ead`.
- Cette branche est evidence-only, créée depuis main `92d945d4f6153dcd3bdb30db10a28ef6f94c3106`. Aucun code source du dépôt n'a été modifié.

**Prochaine action admissible :** faire publier par M03 le câblage de cycle depuis le bail exact ; réconcilier M04 avec le binder Hermes main courant ; exécuter une régression package sur checkout DEV exact et obtenir une revue distincte. Aucune admission, activation ou credential réel avant ces preuves.
