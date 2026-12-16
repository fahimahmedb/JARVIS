# R07 — compatibilité du binder Hermes main / candidat CAS

Date : 16 décembre 2026  
Branche : `support/r07-main-binder-cas-compatibility-review-20261216`  
Base canonique observée : `main@ae587e286d4b1861555806117b2f43929079608b`, ETAT blob `7f7dd7f169e818461dba2620df36e7de36154783`.  
Nature : revue statique de compatibilité, evidence-only. Aucun code produit, ETAT, mandat ou branche M01–M06 modifié.

## Décision

- `PASS_SOURCE_BINDER_SIGNATURE_COMPATIBLE`
- `BLOCK_MAIN_BINDER_CAS_SEMANTICS`
- `BLOCK_M03_ACTIVE_LEASE_CALLSITE_CONTRACT`
- `PARK_PACKAGE_RUNTIME_AND_PROMOTION`

## Preuves source — binder

Le binder main `jarvis/hermes_document.py` blob `e77afaed5b0722eb708af82a577d1851cda19d8b` et le candidat M06 `c23e7d688a330862a7617a2e52765e6b1a83c19a` exposent la même signature `bind_document_tool(native, *, scope, grant, reader=None, is_running, result_reader=None)`. Le strict adapter M04 `m04_controller.py` blob `066ddd668232ce908fad63fd4a716c544bed9034` appelle ce binder avec `result_reader` et `is_running` : pas de mismatch de signature observé.

La sémantique de nettoyage diffère :
- main, lignes 350–382 : contrôle `entry.handler is handler`, puis `registry.deregister(TOOL_NAME, scope=scope)` ; pas de comparaison de l'objet `ToolEntry` exact créé par cette invocation ;
- candidat M06, lignes 350–390 : conserve `owned_entry`, vérifie handler/toolset/identité du schéma, exige `current_entry is owned_entry`, puis appelle `registry.restore_registration(current=owned_entry, previous=None)`.

Le registre Hermes amont épinglé par le manifeste JARVIS (`NousResearch/hermes-agent@750c82d8c6ea29fe0d431cd71d4baef86692eb64`) expose bien `restore_registration` avec comparaison d'identité sous verrou (blob `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f`, lignes 922+). La primitive CAS existe ; le binder main ne l'utilise pas. Le strict adapter candidat a été développé avec le binder CAS c23e. Porter uniquement `m04_controller.py` vers main laisserait une signature compatible mais une garantie de nettoyage plus faible.

## Mise à jour du contrat M04 et du producteur M03

Le commentaire M04 #7759121377 confirme que l'adaptateur consomme un tuple **préexistant** `(lease, scope.is_running)` et n'effectue lui-même aucun `Store.claim`, `renew` ou `finish`. Le candidat `m04/single-claim-consumer-contract-20261216` @ `b4c5439e80d24cf275572865b45d49ea4310e940` ne change que la docstring du contrôleur ; son challenge 4/4 est source-slice avec Store fixture et binder simulé. L'acceptation du seam M04 est donc explicite, mais n'est pas une intégration runtime.

Le producteur M03 `m03/lease-backed-scope-producer-dev-20261216` @ `73450f14da91adb7702b5e2f5f8009498d220235` expose déjà `scope_for_lease(lease, expected_project)` dans `core.py` blob `8d94f837c7c40f39e9478fda6715012883c5c6fe`, lignes 322–341. Cette méthode valide le lease actif, projet, owner et génération, puis retourne le `LeaseScope` sans créer un nouveau claim. Le bridge M03 @ `5265c8c3e520ba7b9d5639aeebe05503b97afee4` expose aussi `Supervisor.claim_document_scope(grant)`, mais cette méthode appelle `Store.claim()` et crée un nouveau bail ; elle ne doit pas être appelée en plus du claim du cycle.

Le véritable `Supervisor.cycle()` appelle `admit_next()` puis `Store.run_once()`, qui possède déjà son claim/observe/finish. Le raccord M03 doit transmettre le bail **déjà actif** de `Store.run_once()` à un exécuteur synchrone, récupérer sa provenance, puis appeler `scope_for_lease` sur le même Store pour produire `(lease, scope.is_running)`. Le callsite réel dans le cycle n'est pas présent ; l'intégration doit aussi résoudre le chevauchement `core.py`/PR99 avant tout hook minimal.

## Décision et prochain geste

- **M06/M04** : intégrer la sémantique CAS du binder dans la surface main, ou démontrer une correction équivalente, puis obtenir une revue distincte.
- **M03** : câbler le lease actif unique du cycle via `scope_for_lease`, sans second claim, en conservant owner/generation/renew/finish et la provenance/origin/`objective_version`.
- **M04** : utiliser le seam accepté au callsite natif, sur checkout DEV exact, puis exécuter la régression package maintenue.

Revue statique seulement : aucun test runtime dans ce lot, car le diff source établit déjà la différence CAS et un test sur le binder candidat ne qualifierait pas le binder main. Les témoins M04 existants 11/11 et 5/5 et le reçu R07 inverse callback ne sont pas rejoués.

Les tentatives locales non retenues de cette reprise ne sont pas des preuves : reproduction 25/25 exclue comme doublon ; scratch 22/22 exclu comme harnais parallèle ; replay modifié de l'ancien témoin exclu par la règle de non-rejeu.

R07 ne modifie pas main, ETAT, MANDAT ou AGENTS ; aucun PR, rebase, merge, déploiement, activation, dépense ou accès réel. Activité de l'ancien fil R07 : `UNKNOWN`, aucune exclusivité revendiquée. C2 reste `STOP/NON_EXECUTED`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, N4/N5 `BLOCK`.
