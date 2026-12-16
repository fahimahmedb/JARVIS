# R07 — réconciliation M03 v2 → M04 et anti-doublon R07 (sans exécution)

## Snapshot canonique consommé

- Main observé : e19111e5f3bd258a8cf0d0000b50e94711a7d01f.
- ETAT.md : blob 6ff82d07a2ead68df44530a4cc0067be6eb71e53.
- Le commit main observé ne modifie que ETAT.md. Les sources M03/M04/M06 pertinentes restent inchangées.
- Les gates main demeurent : BLOCK_F29_TRUSTED_SCOPE_SOURCE_NOT_EXPORTED, BLOCK_M04_UNIQUE_REGISTRY_SCOPE_NOT_PROVIDED, PARK_NATIVE_BINDER_EXECUTION, PARK_TRUSTED_M03_SCOPE_INTERFACE_AND_FULL_PACKAGE. C2 reste STOP/NON_EXECUTED.

## Derniers reçus propriétaires

### M03 lease v2 — source producteur

- Branche : m03/lease-backed-m04-scope-guard-20261216.
- HEAD : af2140d1f391dd5b0dc811b435e3a8a0ab27f7ee.
- Reçu : blob c0a9ba10e9837fa1358e0113f1f64f21d80ef411.
- Témoin : blob 4624129db01d75bf151769478f47cb14217b68ab.
- Terminal : blob 379a99398f837bc7018f30a0f454ec02362ee142.
- Verdict limité : PASS_SCOPE_M03_LEASE_TO_M04_CALLBACK_SOURCE_WITNESS_12_OF_12.
- Correction importante : capture immuable de (task_id, owner, generation), pas de closure sur le dictionnaire mutable ; à chaque poll, relire la ligne active DB et comparer son projet à DocumentGrant.project. Le témoin 12/12 est source-slice + SQLite fixture, pas une intégration producteur.
- Limite : Supervisor.admit_next() ne retourne toujours pas la lease et Supervisor.cycle() ne la transmet pas à M04. Aucune API producteur publique n'est exportée. Request origin et objective_version restent non liés.

### M06 — consommation v2

- Branche : m06/m03-lease-backed-scope-consumer-recheck-20261216.
- Commit : 58c0c84027cf9c59be0275940081fa23382b9d96.
- Reçu : blob a0ed39e86440a93962aaed0b8fe2e76abb9fb3a5.
- Verdict : PASS_SCOPE_M06_M03_IMMUTABLE_LEASE_IDENTITY_RECONCILIATION / KEEP_BLOCK_F29_TRUSTED_SCOPE_SOURCE_NOT_EXPORTED / KEEP_LIMIT_OBJECTIVE_VERSION_AND_REQUEST_ORIGIN_NOT_BOUND / PARK_F29_NATIVE_BRIDGE_AND_RUNTIME / NO_PROMOTION.
- M06 a lu les sources et identités épinglées ; il n'a pas rejoué le test M03. Le reçu M06 v2 supersède le consumer v1 11/11 pour le contrat courant.

### M04 — scope de registre possédé par le contrôleur

- Branche candidate non-main : m04/controller-owned-registry-scope-20261216.
- HEAD : 21f71a58bce9416c61afd181b92023476bfe75c3.
- Reçu : blob 8e7be5fe01ba5fd534bd6d9de629888ddbc3840d.
- Source candidate : commit 7e4e36926bf946a19af86faf6fbc8e0c105f3f17, blob be9c32b853a01f267f4903a2d2ca3217d53083fa.
- Test candidat : commit f62eba75580423ab26518a3730c5759c1123ed50, blob 5dd42cf924c594c129e59500ac64426c13f14d71.
- Verdict source-derived 4/4 : le wrapper guarded_native_document_controller accepte le callback is_running, crée un TemporaryDirectory privé/canonique à l'intérieur du contrôleur et transmet le latch running au binder. Aucun scope caller.
- Limite : binder simulé, pas de registre Hermes natif, pas de CAS M06, pas de package complet, candidat non intégré. BLOCK_M04_UNIQUE_REGISTRY_SCOPE_NOT_PROVIDED reste ouvert sur main.

### M04 — provenance LIVE

- Branche evidence-only : m04/owner-live-transport-provenance-challenge-20261216.
- HEAD : 6b5ed774f20930a714870204ae6cfdc3f83f8831.
- Reçu : blob 60260381220255c4fcb00700cda471e3c0336487.
- Finding source-derived : un reader exact et un adaptateur exact peuvent masquer leurs méthodes sur l'instance ; le garde accepte, conserve le label LIVE et n'appelle pas le GET. Verdict PARK_OWNER_LIVE_BINDING_CANDIDATE_UNTIL_READER_OWNERSHIP_IS_ENFORCED / BLOCK_FULL_PACKAGE_TESTS. Le finding vise le candidat non intégré, pas le main.

## Contrat M03 → M04 : décision statique R07

- Le callback is_running proposé par M03 v2 est compatible à la signature avec le contrôleur M04 main et le wrapper candidat M04 scope-owned.
- Le wrapper M04 candidat résout seulement le sous-problème du scope unique côté design ; il ne publie pas la lease M03 et n'est pas intégré/testé contre le binder natif.
- M03 doit publier une API producteur typée, non exposée au modèle, qui capture l'identité immuable de la claim exacte et compare le projet relu en DB à DocumentGrant.project à chaque poll.
- M04 doit accepter ce callback ou une alternative typée, intégrer le wrapper scope-owned et imposer l'ownership du reader LIVE ; l'origine de requête et objective_version restent des exigences distinctes.
- Aucune exécution native du binder n'est admissible avant admission DEV synthétique distincte et revue indépendante.

## Anti-doublon R07

Un autre lot R07 est déjà publié : branche support/r07-m04-m05-m06-ts-composition-20261216, HEAD 6cf1876800997dc9fec56ea0d3098064af949f84, reçu blob 552826d854f83cd433e9b61c64e594192983e597, réconciliation blob 3791a2a724bc265da0fe21f576635060ce57c6a5.

Il a exécuté M04 document_result exact → M05 TypeScript exact PR94 HEAD 5c10589d → M06 transfer/receipt exact en DEV synthétique. Le parser a refusé ../private.txt et les segments vides ; M06 a refusé authority UNKNOWN, hash de page altéré, citation non liée et révocation finale. Il a conclu PASS_SCOPE_R07_M04_M05_CURRENT_PR94_TO_M06_TRANSFER_DEV_ONLY / BLOCK_TRUSTED_M03_ORIGIN_AND_M04_UNIQUE_REGISTRY_SCOPE / PARK_NATIVE_BINDER_AND_FULL_ROUTE. Aucun binder Hermes natif, aucun scope M03 authentifié, aucun projet réel ni activation. R07 ne rejoue pas cette composition.

## Statut de cette note

- L'observation locale non admissible consignée dans RECEIPT.md n'est pas consommée comme PASS ; le scratch local a été supprimé.
- NO_CHANGE_REQUIRED aux sources produit et aux reçus propriétaires existants.
- PARK pour tout nouveau test natif ou full-route jusqu'à publication M03, intégration M04, admission DEV et revue distincte.
- L'activité physique de l'ancien chat reste UNKNOWN. Le commentaire R07 #7757155633 prouve qu'un lot R07 était encore publié à 02:37:05Z ; cela ne permet pas d'identifier le chat ni de prouver son arrêt.
- Aucun test, code produit, main, ETAT, permission, STOP, service, runtime, PR, merge, activation ou effet externe modifié par cette réconciliation.
