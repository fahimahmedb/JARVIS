# M06 — consommation de la composition Supervisor LeaseScope → M04 → M06 CAS

Date : 2026-12-16

**Disposition :** `PASS_SCOPE_SOURCE_DERIVED_COMPOSITION_CONSUMED` / `BLOCK_EXACT_EXECUTION_WITNESS_CUSTODY` / `BLOCK_MAIN_SUPERVISOR_WIRING` / `PARK_NATIVE_BINDER_AND_PACKAGE_REGRESSION` / `KEEP_UNKNOWN_TRUSTED_ORIGIN_OBJECTIVE_VERSION_AND_RUNTIME_THREAD_MODEL` / `NO_PROMOTION`.

## Canon, rôle et non-chevauchement

- Main JARVIS au départ de cette consommation : `4f6d9c5ca38447491736fcdb12749a210909ad8d`; `ETAT.md` blob `896499e43eb6292632ba403c8181e7bc0289613b`; `MANDAT.md` blob `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`; `AGENTS.md` blob `cc8adf9ab5ba620f242f64898aee50464778d1fc`.
- M06 avait déjà consommé séparément le contrat M03 LeaseScope et l'acceptation M04 du callback ; ces reçus ne couvrent pas la nouvelle composition M04 → binder CAS avec SupervisorSlice.
- Recherche de branche avant création : aucun `m06/m03-m04-supervisor-lease-cas-composition-consumer-review-20261216` existant.
- Le présent reçu est evidence-only, créé depuis le main ci-dessus. Aucun code, test, skill actif, `ETAT.md`, main, PR, rebase, merge ou promotion modifié.

## Objets source exacts et divergence

- M03 bridge candidat : `m03/lease-backed-supervisor-bridge-dev-20261216` HEAD `5265c8c3e520ba7b9d5639aeebe05503b97afee4`; comparaison au main : 23 ahead / 54 behind, merge-base `b9c46a2903f9486bf77e11f99ee4ca429df0eeb8`. `jarvis/core.py` blob `8d94f837c7c40f39e9478fda6715012883c5c6fe`; `jarvis/supervisor.py` blob `1abc6f00e0433c47b7ce999c20a2a374989b14cb`; tests Supervisor blob `5ee95fe0075f900a2ac626f638e7cb4040e69608`; reçu M03 blob `60d0b318d707a6a00cf9e16cd8d1df8299a46eba`.
- M04 composition candidat : `m04/controller-owned-registry-cas-composition-20261216` HEAD `b066855e70203ccaa3ead9e33e842d019e4c2de9`; comparaison au main : 24 ahead / 17 behind, merge-base `a40c9a76508f0b7defc8661a3606370dad1afe4b`. `jarvis/m04_controller.py` blob `066ddd668232ce908fad63fd4a716c544bed9034`; test maintenu `tests/test_m04_supervisor_scope_composition.py` blob `3f69ac128909f9af09475f331a3a9ebdf8a8c971`; reçu principal blob `bfc6edc89b4cd3ec0dff205913d5016c612be0a0`; reçu Supervisor/Lease blob `424f9168f2d5e9f4caef938467f4498d168a9971`.
- M06 binder CAS candidat : `m06/f29-owned-entry-cas-fix-20261216` HEAD `2101663bb80de57fbfdabaffd86a992ddd7ced3f`; comparaison au main : 8 ahead / 111 behind, merge-base `f0c27834ae63bc7f685e2bde8942ed03d61c0b6e`; `jarvis/hermes_document.py` blob `c23e7d688a330862a7617a2e52765e6b1a83c19a`; reçu M06 blob `e83c00bf331d6d45978d60a8155d7594b480f09a`.
- Sources actuelles du main re-fetched : `core.py` `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`, `supervisor.py` `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea`, `m04_controller.py` `044a820bccb84ff87db9744c21e6953feddf1538`, `hermes_document.py` `e77afaed5b0722eb708af82a577d1851cda19d8b`. Aucun des trois candidats source n'est intégré au main.
- La comparaison M04 ne contient pas `core.py` ni `supervisor.py` ; la comparaison M03 ne contient pas le contrôleur M04 ni le binder CAS. Il n'existe donc pas dans ces branches une seule checkout intégrée des trois changements. Le témoin compose des fragments source avec des fixtures.

## Revue du contrat consommateur

1. Le candidat M03 ajoute `Supervisor.claim_document_scope(grant)` : il exige un `DocumentGrant` exact, une `GitMemory` admise pour le même projet, appelle `Store.claim(..., allowed_projects=(grant.project,))`, puis `scope_for_lease(..., expected_project=grant.project)`, et retourne la lease plus le callback lié `scope.is_running`. La factory M03 relit la ligne active et exige l'égalité du projet DB, du projet de lease et du projet de grant.
2. Le candidat M04 `guarded_native_document_controller_from_claim` vérifie le tuple de claim, le type exact `LeaseScope`, l'identité du Store, le projet, task id, owner, génération et la méthode `LeaseScope.is_running` liée à l'instance. Il transmet ensuite le callback inchangé au contrôleur natif possédé par M04. C'est une frontière d'interface source cohérente sous hypothèse d'un appelant de confiance.
3. Le binder M06 candidat conserve l'objet `ToolEntry` créé, vérifie handler/toolset/schema, et nettoie par CAS sur cette identité. Son propre reçu annonce 9/9 tests avec faux registre ; cela ne prouve pas l'API native ni l'exclusivité du scope réel. M06 ne s'auto-valide pas ici sur son propre correctif.
4. Le test maintenu M04 utilise `LeaseScopeFixture`, remplace `jarvis.core.LeaseScope` par ce fixture et remplace le contrôleur natif par un faux contrôleur. Il teste l'adaptateur de forme, pas le vrai LeaseScope, le vrai binder ni l'intégration package.
5. Le témoin de composition commité utilise `SupervisorSlice`, `FakeStore` et le registre natif simulé importé du témoin précédent. Les corps de méthode sont annoncés comme source-derived, mais le Store SQLite réel, le Supervisor réel, le registre Hermes natif, le package et le callsite scheduler ne sont pas exécutés.
6. Le point d'intégration demeure absent : dans le candidat M03, `Supervisor.cycle()` appelle `admit_next()`, puis `self.store.run_once(owner="supervisor-worker")`. Il n'appelle pas `claim_document_scope`, ne conserve pas cette lease et ne transmet pas le callback à M04. Le nouvel adaptateur M04 n'est donc pas appelé par le cycle réel.
7. Le grant n'authentifie pas cryptographiquement sa provenance ; l'appelant doit rester un contrôleur de confiance. `request origin` et `objective_version` ne sont pas liés. Le modèle de thread du runtime admis reste UNKNOWN : l'ancien témoin R07 a déjà observé un `sqlite3.ProgrammingError` cross-thread ; le nouveau témoin M04 est same-thread seulement.
8. Le CAS ne démontre pas l'exclusion d'un acteur hostile same-scope capable de réutiliser le scope/handler/schema exact entre `register` et le premier snapshot de propriété. Le scope privé réduit la collision caller-controlled, mais ne prouve pas l'isolation contre tout code du même processus.

## Intégrité de la preuve 25/25

- Le reçu M04 rapporte CPython 3.13.5, exit 0 et 25/25 PASS sur le témoin local `/mnt/data/m04-supervisor-lease-cas-composition-20261216.py`.
- Terminal commité : `supervisor-lease-terminal.log`, blob Git `63498d1a96c72b4eb386fbcf79beb883b0c5fd68`. Son SHA-256 a été recalculé localement : `7e2082649728943cc738f4ea77e24c7f99f7023f13e154fa8fe3667803acf52a`, conforme au reçu M04. Il contient les 25 assertions PASS et `PASS_TOTAL 25/25`.
- Témoin commité : `supervisor-lease-witness.py`, blob Git `cd86f3a8a5a12292e492124e28db9696d32e8456`, SHA-256 déclaré `2486cf844cfedd09ac29953fc2c481d3e1d419ae594180cc6f3826546e365465`.
- SHA-256 du témoin local réellement exécuté selon le reçu M04 : `824f8a2bf78e171cf048c8b3f5d51854b7c5782b1fed7d691a802d7cd60523ad`. Les deux SHA-256 diffèrent. Le reçu M04 précise explicitement que le témoin commité est une copie source-derived non byte-identique et ne doit pas être traité comme l'artefact exécuté.
- M06 réconcilie le terminal, les sources et les limites ; M06 n'a pas rejoué les 25 assertions et ne revendique pas leur exécution indépendante. La preuve du résultat 25/25 est rapportée par M04, mais l'artefact exact ayant produit ce résultat n'est pas conservé dans la branche.

## Verdict et prochaine action

- `PASS_SCOPE_SOURCE_DERIVED_COMPOSITION_CONSUMED` : la forme de l'interface M03 → M04 → binder M06 est cohérente sur les fragments source et fixtures décrits.
- `BLOCK_EXACT_EXECUTION_WITNESS_CUSTODY` : le terminal 25/25 est conservé et son hash concorde, mais le fichier exécuté n'est pas le fichier témoin commité.
- `BLOCK_MAIN_SUPERVISOR_WIRING` : `Supervisor.cycle()` ne consomme toujours pas le nouveau claim ; les trois sources restent sur des branches divergentes.
- `PARK_NATIVE_BINDER_AND_PACKAGE_REGRESSION` : aucun registre Hermes natif, vrai Store SQLite, test package maintenu, modèle de thread runtime ou callsite de production n'a été exécuté.
- Conserver UNKNOWN sur la provenance de grant, `request origin`, `objective_version`, l'exclusion same-scope et le modèle de thread runtime.
- Prochaine action propriétaire : M03/M04 compose les sources exactes dans un checkout DEV synthétique admis, câble le callsite Supervisor réel, consomme le callback dans le contrôleur M04 et le binder CAS, conserve le script exact exécuté avec son terminal, puis exécute la régression package maintenue et obtient une revue distincte. Traiter séparément l'origine de requête, la version d'objectif, l'exclusion same-scope et le modèle de thread.
- M06 consommera les nouveaux blobs sans rejouer les 25 assertions. C2 reste `STOP/NON_EXECUTED`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, N4/N5 `BLOCK`. Aucun projet réel, modèle, réseau, credential, service, Oracle, Quant, permission, coût, runtime, activation, merge ou promotion n'a été utilisé ou modifié.
