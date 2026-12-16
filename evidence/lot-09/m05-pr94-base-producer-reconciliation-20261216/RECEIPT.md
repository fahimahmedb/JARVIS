# M05 — réconciliation du producteur M04 avec la base de PR94

Date : 16 décembre 2026

**Verdict :** `PASS_SCOPE_M05_STATIC_CONTRACT_MATCH_CURRENT_MAIN` / `FINDING_PR94_BASE_PRODUCER_API_STALE` / `PARK_PR94_INTEGRATION`.

## Sujet et identités exactes

- Main observé : `894ee86dda7fe4d1d0f1e86893a7b74f097da100`.
- PR #94 : OPEN/DRAFT, non fusionnée ; HEAD `5c10589d4ce4f1b090fd0d11d3ca7a5db040137c`, branche `support/m05-projection-contract-bounds-20261215`.
- Base réelle de PR #94 : `dev/m05-native-terminal-boundary-20261213` @ `cd93b92726967176acaf8b21e164db1eb5bcfa2e`.
- Candidat test-only : `m05/pr94-fixture-coherence-20261216` @ `0695d90be73decc5a32bb9a05c74cd2ddfd2a813`.
- Parseur M05 au HEAD PR94 : `m05-consultation-summary.ts`, blob `3731b4306767f8c4592f65c8c0a6f54d77aedb56`; core blob `3199bb1029367c2a2d446aaf3c827e304f358c06`.
- Test de contrat consommateur : `producer-contract.test.mjs`, blob `c29ccbd295c0e8bb570a4ead1732a4b611b109cd`.

## Réconciliation source M04 → M05

Sur le main observé :
- `jarvis/hermes_document.py` blob `e77afaed5b0722eb708af82a577d1851cda19d8b`.
- `jarvis/memory.py` blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.
- `jarvis/core.py` blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.

La source M04 actuelle accepte `find_many` avec une à quatre requêtes distinctes ; `document_result` construit `searches` et les métadonnées de projection ; `_checked_projection` contrôle la forme et les bornes ; le schéma natif expose `find_many`. `memory.document_matches` fournit les champs de résultat attendus (requête, lignes correspondantes, nombre montré/omis, sélection, extraits, offsets UTF-8 et pages).

Sur la base réelle de PR94 :
- `jarvis/hermes_document.py` blob `7dddf3bc972362b61eca2ad3079cb24056845f6f`.
- `jarvis/memory.py` blob `d2082b3e6d81836a878d6eea5275d28a628ce542`.
- `jarvis/core.py` blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.

Le producteur de cette base n'expose que `index` et `find` dans le binder/schema ; il ne contient ni `find_many`, ni `document_result`, ni `_checked_projection`. Le core est identique. La différence de contrat est donc localisée dans les surfaces documentaires M04, pas dans `core.py`.

Le parseur M05 courant attend précisément une collection `searches` d'une à quatre requêtes distinctes. Le test `producer-contract.test.mjs` exerce des projections JSON synthétiques ; il n'importe ni n'exécute le producteur M04. Le raccord source courant est cohérent statiquement, mais aucune exécution producteur→consommateur n'est démontrée par ce contrôle.

## Réconciliation des branches

- Comparaison HEAD PR94 → candidat : 7 commits ahead / 0 behind, cinq chemins uniquement (trois tests, reçu, résumé) ; parser et core inchangés.
- Comparaison main observé → candidat : diverged, 154 ahead / 522 behind, merge-base `f58ab30710f217b11912e5251eb3dccac63ac885`.
- La base de PR94 reste au SHA historique `cd93b92726967176acaf8b21e164db1eb5bcfa2e`. PR94 n'a pas été modifiée.

## Tests, challenge et limites

- Le strict TypeScript et la suite source M05 64/64 déjà consignés dans le reçu PR94 blob `87ed65f1d63f44c8e2e4457655ccde0954aa9245` sont réutilisés sans rejeu.
- Le test de compatibilité parseur/état R07 9/9 déjà consigné dans le reçu `dev/m05-r07-current-parser-compat-20261216`, blob `410554288fb3f7f51b591bbe7125ff8ed0ed46d0`, est réutilisé sans rejeu ; sa lignée producteur originale reste UNKNOWN.
- Aucun test n'a été exécuté dans le présent lot. Vérification statique des blobs et des différences de source uniquement.
- Contre-exemple décisif : appliquer le consommateur `searches/find_many` sur la base PR94 actuelle laisserait un producteur qui n'offre que `find`. Le test consommateur synthétique ne ferme pas cette incompatibilité de base.
- Aucun parseur, core, producteur, fixture, PR, service, runtime, authentification, permission, STOP, coût, installation, déploiement, Oracle, Quant ou activation modifié.

## Décision et prochaine action

Le contrat M05 est aligné statiquement sur le producteur M04 de main courant, mais la base PR94 reste incompatible et la branche candidate est fortement divergente du main courant. **PARK** : ne pas rebaser, fusionner, changer la base ou mettre à jour PR94 dans ce lot. Si une intégration est poursuivie, elle exige un nouveau chemin M05 isolé sur une base producteur actuelle et une preuve producteur→consommateur synthétique exacte, sans assimiler ce travail à la qualification native.

Maintenir sans changement :
- `BLOCK_M05_BUILD_AUTHORIZED_PATH`
- `BLOCK_LOCAL_BROWSER_POLICY`
- `BLOCK_APPROVED_RENDERER_FIXTURE_HANDOFF`
- `BLOCK_MOBILE_ENVIRONMENT_ADMISSION`
- C2 : `STOP / NON_EXECUTED`
