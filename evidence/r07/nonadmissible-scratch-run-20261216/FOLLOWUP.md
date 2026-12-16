# R07 — réconciliation M03 → M04 et anti-doublon R07 (sans exécution)

## Snapshot canonique consommé

- Main observé : f6072ba3f8988afeba12537ef7afd7a7619f1a74.
- ETAT.md : blob 23c211034eebd7cf1c1275b8064b3349cfeb99d5.
- Le commit main observé ne modifie que ETAT.md. Les sources M03/M04/M06 pertinentes restent inchangées.
- Les gates main demeurent : BLOCK_F29_TRUSTED_SCOPE_SOURCE_NOT_EXPORTED, BLOCK_M03_SUPERVISOR_WIRING_NOT_PRESENT, BLOCK_M04_UNIQUE_REGISTRY_SCOPE_NOT_PROVIDED, BLOCK_SUPERVISOR_LEASE_WIRING_AND_TRUSTED_ORIGIN, BLOCK_M04_SOURCE_READER_COMPATIBILITY, PARK_NATIVE_BINDER_AND_RUNTIME, PARK_FULL_PACKAGE_AND_LIVE_TRANSPORT. C2 reste STOP/NON_EXECUTED.

## M03 typed LeaseScope — candidat DEV

- Branche : m03/lease-backed-scope-producer-dev-20261216.
- HEAD : 73450f14da91adb7702b5e2f5f8009498d220235.
- Reçu : blob 2683e497b4a8a8ca57bb4ca616e269dab13ce7bd.
- Source candidate jarvis/core.py : blob 8d94f837c7c40f39e9478fda6715012883c5c6fe.
- Tests candidats tests/test_core.py : blob fccd5edd90bbccb9e13f99ae159a18be4faf4953.
- Témoin : blob 0a1b71af7ab09aefb920543f4af6626ce2df9fca ; terminal : blob ab19609c84994030acf3586dfd3a93a8304c666a.
- Verdict limité : PASS_SCOPE_M03_TYPED_LEASE_SCOPE_FACTORY_DEV_8_OF_8 / PARK_M03_M04_HANDOFF_PENDING_SUPERVISOR_WIRING_M04_ACCEPTANCE_AND_TRUSTED_ORIGIN / NO_PROMOTION.
- La candidate ajoute LeaseScope frozen et Store.scope_for_lease(lease, expected_project). La fabrique vérifie la claim, l'identité, le propriétaire, la génération et le projet DB ; le handle expose un poll is_running() fail-closed. Le callback scope.is_running est compatible à la signature avec le callback M04.
- Les 8/8 sont un témoin source-slice/SQLite réduit ; les tests maintenus n'ont pas été exécutés dans un checkout complet. Le candidat ne câble pas Supervisor et ne fournit ni origine de requête ni objective_version. core.py chevauche PR99 ; aucune fusion/rebase.

## M06 — consommation du candidat typed LeaseScope

- Branche : m06/m03-typed-lease-scope-consumer-review-20261216.
- Commit : e84c920a9ecc832cae808ca35de095bef7c85520.
- Reçu : blob a5e0fe77373bdba6ea356e156ba2184480d629eb.
- Verdict : PASS_SCOPE_M06_TYPED_LEASE_SCOPE_FACTORY_CONSUMER_REVIEW / BLOCK_M03_SUPERVISOR_WIRING_NOT_PRESENT / PARK_M03_M04_HANDOFF_PENDING_M04_ACCEPTANCE_AND_TRUSTED_ORIGIN / KEEP_UNKNOWN_OBJECTIVE_VERSION / NO_PROMOTION.
- M06 confirme la compatibilité structurelle du callback, mais constate que Supervisor.admit_next() ne retourne pas la lease exacte et Supervisor.cycle() ne transmet pas scope.is_running à M04. LeaseScope est un handle in-process, pas une capability cryptographique ; expected_project doit venir du code M03 de confiance. Pas de preuve de chemin producteur→consommateur intégré, de régression package ou d'atomicité d'effet distant avec STOP/expiration.

## M04 — acceptation du callback M03

- Branche evidence-only : m04/lease-scope-callback-contract-acceptance-20261216.
- Commit : f6f7904d7669690a640ef3e7fca97cd53604ed3d.
- Reçu : blob 5e7cafff7832051485b677a0a80b6b0a90bcc6f0.
- Verdict : PASS_SCOPE_M04_ACCEPTS_M03_LEASE_SCOPE_CALLBACK / BLOCK_SUPERVISOR_LEASE_WIRING_AND_TRUSTED_ORIGIN / PARK_NATIVE_BINDER_AND_RUNTIME.
- M04 accepte au niveau interface DEV le bound method scope.is_running, créé depuis le chemin M03 de confiance avec expected_project provenant du grant fiable. Le contrôleur exige un callable et le résultat exact True ; False, valeur non booléenne ou exception ferme le contexte avec révocation sticky.
- Cinq assertions source-derived PASS ; le témoin M03 8/8 est réutilisé sans rejeu. Aucun code M04 modifié, aucun package complet, aucun binder natif, aucun runtime. Cette acceptation ne crée pas le chemin Supervisor manquant.

## M04 — scope de registre possédé par le contrôleur

- Branche candidate non-main : m04/controller-owned-registry-scope-20261216.
- HEAD : 21f71a58bce9416c61afd181b92023476bfe75c3.
- Reçu : blob 8e7be5fe01ba5fd534bd6d9de629888ddbc3840d.
- Source candidate jarvis/m04_controller.py : commit 7e4e36926bf946a19af86faf6fbc8e0c105f3f17, blob be9c32b853a01f267f4903a2d2ca3217d53083fa.
- Test candidat : commit f62eba75580423ab26518a3730c5759c1123ed50, blob 5dd42cf924c594c129e59500ac64426c13f14d71.
- Verdict source-derived 4/4 : guarded_native_document_controller accepte le callback is_running, crée un TemporaryDirectory privé/canonique à l'intérieur du contrôleur et transmet le latch running au binder. Aucun scope caller.
- À la signature, ce wrapper peut consommer scope.is_running du candidat M03. Compatibilité statique seulement : binder simulé, pas de registre Hermes natif, pas de CAS M06, pas de package complet, candidat non intégré. BLOCK_M04_UNIQUE_REGISTRY_SCOPE_NOT_PROVIDED reste ouvert sur main.

## M04 — lecteur LIVE possédé par le contrôleur et revue M06

- Branche candidate non-main : m04/owner-live-controller-owned-reader-20261216.
- HEAD : d875cea2a68d0cbf615a795e6d2c7d59bca1dc23.
- Reçu M04 : blob e6267904e9b9c09b07574acbf0154a041f117382.
- Source candidate owner_document.py : commit d6f8da4de7fc5c3c3462b0252b4dc41acc8ab56, blob 3095efa5ef5fa121057dfbabe309d3132fda527e.
- Test candidat : commit 1db9c510c9bb719a610ca14e2fcac2405d94bc64, blob f0da4a00dc0d6b0f33fad823c1f09ed6fa07e55.
- Revue M06 : branche m06/m04-live-public-api-consumer-review-20261216, commit c137578999f9d8ca95a73c19d95b96c738063874, reçu blob afe094db8eb6551385eb61bd4024faef6f2d030c.
- Verdict M06 : PASS_SCOPE_M06_M04_PUBLIC_LIVE_API_BOUNDARY_RECONCILIATION / PARK_FULL_PACKAGE_AND_LIVE_TRANSPORT / NO_CHANGE_REQUIRED_TO_MAIN_SOURCE / NO_PROMOTION.
- L'API publique inspect_documents refuse LIVE caller-owned avant consultation du reader ; inspect_live construit son propre GitHubDocumentReader. Trois assertions source-derived ; pas de vrai GET, token, réseau ni package complet. Le worker privé reste appelable par du code arbitraire dans le même processus : ce n'est pas une sandbox.
- Le candidat et sa revue restent non-main. BLOCK_M04_SOURCE_READER_COMPATIBILITY et T04 BLOCK_REAL_M04_ADMISSION restent actifs sur main.

## Compatibilité et prochaine séquence

- Le contrat de callback M03 est désormais accepté par M04 au niveau interface DEV ; le blocage suivant est le câblage de la lease exacte dans Supervisor/controller de confiance.
- M03 doit transmettre la claim exacte issue de Store.claim() à Store.scope_for_lease, puis fournir scope.is_running à M04 sans exposition au modèle/mobile/utilisateur. L'origine de requête et objective_version restent des exigences séparées.
- M04 doit intégrer le scope de registre possédé par le contrôleur, le lecteur LIVE possédé et les tests maintenus sur checkout exact ; les reçus candidats ne prouvent pas cette intégration.
- M06 doit reconsommer les nouveaux reçus intégrés. R07 ne teste la composition complète qu'après admission DEV synthétique distincte, checkout exact, régression package maintenue et revue indépendante.
- Aucun test natif binder/CAS, full-route, LIVE transport ou projet réel n'est admissible avant ces preuves.

## Anti-doublon R07

Un autre lot R07 est déjà publié : branche support/r07-m04-m05-m06-ts-composition-20261216, HEAD 6cf1876800997dc9fec56ea0d3098064af949f84, reçu blob 552826d854f83cd433e9b61c64e594192983e597, réconciliation blob 3791a2a724bc265da0fe21f576635060ce57c6a5.

Il a exécuté M04 document_result exact → M05 TypeScript exact PR94 HEAD 5c10589d → M06 transfer/receipt exact en DEV synthétique. Le parser a refusé ../private.txt et les segments vides ; M06 a refusé authority UNKNOWN, hash de page altéré, citation non liée et révocation finale. Il a conclu PASS_SCOPE_R07_M04_M05_CURRENT_PR94_TO_M06_TRANSFER_DEV_ONLY / BLOCK_TRUSTED_M03_ORIGIN_AND_M04_UNIQUE_REGISTRY_SCOPE / PARK_NATIVE_BINDER_AND_FULL_ROUTE. Aucun binder Hermes natif, aucun scope M03 authentifié, aucun projet réel ni activation. R07 ne rejoue pas cette composition.

## Statut de cette note

- L'observation locale non admissible consignée dans RECEIPT.md n'est pas consommée comme PASS ; le scratch local a été supprimé.
- NO_CHANGE_REQUIRED aux sources produit et aux reçus propriétaires existants.
- PARK pour tout nouveau test natif ou full-route jusqu'à câblage M03, intégration M04, admission DEV et revue distincte.
- L'activité physique de l'ancien chat reste UNKNOWN. Le commentaire R07 #7757155633 prouve qu'un lot R07 était encore publié à 02:37:05Z ; cela ne permet pas d'identifier le chat ni de prouver son arrêt.
- Aucun test, code produit, main, ETAT, permission, STOP, service, runtime, PR, merge, activation ou effet externe modifié par cette réconciliation.
