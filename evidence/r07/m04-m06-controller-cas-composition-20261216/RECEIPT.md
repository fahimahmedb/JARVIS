# R07 — composition M04 controller-owned scope × M06 owned-entry CAS

Date : 16 décembre 2026  
Disposition : `PASS_SCOPE_R07_M04_CONTROLLER_M06_CAS_SOURCE_COMPOSITION_7_OF_7` / `PARK_NATIVE_HERMES_BINDER_EXECUTION` / `KEEP_BLOCK_M03_SUPERVISOR_WIRING_NOT_PRESENT` / `NO_PROMOTION`.

## Objet et anti-chevauchement

Nouveau lot R07 de composition fonctionnelle entre deux candidats exacts, distinct des précédents témoins M04→Hermes→M06 et des tests unitaires séparés M04/M06 :

- wrapper M04 `guarded_native_document_controller`, qui crée le scope privé et le garde jusqu'à la fin du binder ;
- binder M06 `bind_document_tool`, qui conserve l'identité de l'entrée initialement enregistrée et utilise le CAS de nettoyage.

Le test exécute ces deux fragments de source ensemble. Le contrôleur de lecture M04 et le registre Hermes sont simulés. Il ne s'agit **ni** d'un import du package JARVIS complet, **ni** d'une exécution du registre Hermes natif, **ni** d'une admission runtime.

Le lot est publié sur une nouvelle branche R07 dédiée. Il ne modifie aucune branche M04/M06, aucune branche R07 antérieure, `main` ou `ETAT.md`. L'activité physique de l'ancien fil R07 demeure `UNKNOWN` ; aucune exclusivité de fil n'est revendiquée.

## Canon et objets exacts

- Main au début de la recette : `865fe735ec0ea4a05ad1aeabae4cbb0541fca29b`, `ETAT.md` blob `5de5a768763e4347875bc139b5c94eb7b4cd9971`.
- Main au moment de publier le reçu : `9f1f90e7742205ea9cf4b0c8f7a83a42388282e0` (parent `f166133b992e41e839dc1031d18fd012a656ac9f`), `ETAT.md` blob `2d29136ec3d3607260b2661c2bfa2b1ef1e8e0c3`. Depuis le main de test `865fe735...`, les commits intermédiaires `9ff337...`, `4fbbea2...`, `a32db7...`, `f166133...` et `9f1f90...` sont documentaires ; les sources produit M04/M06/M03 restent aux blobs indiqués.
- M04 : branche `m04/controller-owned-registry-scope-20261216`, HEAD `21f71a58bce9416c61afd181b92023476bfe75c3`, source `jarvis/m04_controller.py` blob `be9c32b853a01f267f4903a2d2ca3217d53083fa`, test maintenu blob `5dd42cf924c594c129e59500ac64426c13f14d71`, reçu blob `8e7be5fe01ba5fd534bd6d9de629888ddbc3840d`. Comparaison à main publication : 7 ahead / 19 behind, branche divergente et non intégrée.
- M06 : branche `m06/f29-owned-entry-cas-fix-20261216`, HEAD `2101663bb80de57fbfdabaffd86a992ddd7ced3f`, source `jarvis/hermes_document.py` blob `c23e7d688a330862a7617a2e52765e6b1a83c19a`, reçu blob `e83c00bf331d6d45978d60a8155d7594b480f09a`. Comparaison à main publication : 8 ahead / 64 behind, branche divergente et non intégrée.
- M06 fonction `bind_document_tool` : SHA-256 du fragment sans décorateur ni newline final `e7426c5d3c97bda5af41eeae7e74866390971ad46831926fb89896d5dcea8f80`, identique au hash annoncé dans le reçu M06 et vérifié par le script.
- M04 fonction `guarded_native_document_controller` : SHA-256 du fragment sans décorateur ni newline final `5cffc54f446dac6c7b7835c1daa0686f7ea65efd6b1db62b8ff5ca5cee858073`.
- API du registre Hermes consultée en lecture seule : dépôt `NousResearch/hermes-agent`, commit `750c82d8c6ea29fe0d431cd71d4baef86692eb64`, `tools/registry.py` blob `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f`. Méthodes examinées : `snapshot_registration` (617–621), `get_tool_names_for_toolset` (629–630), `register` (778–854), `restore_registration` (922–950). `register`, snapshot et restore prennent des verrous séparés ; l'atomicité register→premier snapshot n'est donc pas démontrée.
- M03 candidat typé séparé : branche `m03/lease-backed-scope-producer-dev-20261216`, HEAD `73450f14da91adb7702b5e2f5f8009498d220235`, `jarvis/core.py` blob `8d94f837c7c40f39e9478fda6715012883c5c6fe`, tests `tests/test_core.py` blob `fccd5edd90bbccb9e13f99ae159a18be4faf4953`, reçu blob `2683e497b4a8a8ca57bb4ca616e269dab13ce7bd`. Comparaison à main publication : 8 ahead / 7 behind. Ce candidat `LeaseScope` / `Store.scope_for_lease()` n'est pas consommé par le présent témoin ; son propre verdict reste `PARK_M03_M04_HANDOFF_PENDING_SUPERVISOR_WIRING_M04_ACCEPTANCE_AND_TRUSTED_ORIGIN`.
- Revue M06 de la frontière M03/M04 : branche `m06/m03-m04-scope-bridge-consumer-recheck-20261216`, HEAD `c30eccad18471d78f4d4b674354b0bc00175a6d3`, reçu blob `0ee35a1b3bf4877e1a3b25f9227d4623a2b8c0b5` ; elle maintient `BLOCK_M03_PUBLIC_LEASE_PRODUCER_NOT_EXPORTED`, `PARK_NATIVE_BINDER_CAS_COMPOSITION` et `UNKNOWN_REQUEST_ORIGIN_AND_OBJECTIVE_VERSION`.
- Revue M06 spécifique du candidat `LeaseScope` : branche `m06/m03-typed-lease-scope-consumer-review-20261216`, HEAD `e84c920a9ecc832cae808ca35de095bef7c85520`, reçu blob `a5e0fe77373bdba6ea356e156ba2184480d629eb`. Elle confirme que `scope.is_running` est structurellement compatible avec le callback M04, mais garde `BLOCK_M03_SUPERVISOR_WIRING_NOT_PRESENT`, `PARK_M03_M04_HANDOFF_PENDING_M04_ACCEPTANCE_AND_TRUSTED_ORIGIN` et `KEEP_UNKNOWN_OBJECTIVE_VERSION`. Le `LeaseScope` garde une référence `_store` mutable : `frozen=True` n'en fait ni une capability cryptographique ni une preuve d'identité du caller.
- Sources `main` à la publication : contrôleur M04 `044a820bccb84ff87db9744c21e6953feddf1538`, Hermes document `e77afaed5b0722eb708af82a577d1851cda19d8b`, M03 core `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`, supervisor `d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea`.

## Composition exécutée

Le fragment M04 appelle le fragment M06 et lui transmet le scope absolu généré par `TemporaryDirectory`, le grant synthétique, le callback `result_reader` et le callback `is_running`. Le scope n'est pas un paramètre du caller. Le registre simulé reproduit uniquement les sémantiques nécessaires du pin Hermes : overlay de session courant, fallback global/profil, snapshot local et `restore_registration` par identité.

Le modèle de registre est borné aux méthodes consultées : `session_tool_scope`, `current_session_tool_scope`, `current_scope_key`, `get_entry`, `snapshot_registration`, `get_tool_names_for_toolset`, `register`, `restore_registration`. Il ne reproduit pas les verrous, alias, bookkeeping, tous les chemins de dispatch ni les threads natifs.

Le candidat M03 `LeaseScope` n'est volontairement pas câblé ici : son reçu et la revue M06 indiquent que le chemin Supervisor vers M04, l'acceptation M04 et la provenance fiable restent dus. Le garde M04 est donc un stub synthétique dans cette composition.

## Exécution et résultats

- Environnement : CPython `3.13.5`, Linux `6.18.64 x86_64`.
- Commande : `python3 -I -B -S composition.py`.
- Process exit : `0`.
- Résultat : **7/7 PASS**, 0 échec, 0 erreur.
- Le hash de la fonction M06 extraite du script correspond exactement au SHA-256 du fragment annoncé par le reçu M06.

Cas exécutés :

1. Deux contextes imbriqués obtiennent deux scopes privés distincts ; chaque binder nettoie son entrée ; le scope interne est supprimé avant le scope externe.
2. La sortie exceptionnelle nettoie l'entrée possédée et le répertoire temporaire.
3. Un remplacement par le même handler et le même toolset mais un nouvel objet `ToolEntry` est préservé ; le cleanup retourne `NATIVE_DOCUMENT_CLEANUP_CONFLICT` au lieu de supprimer le remplacement.
4. Un toolset global homonyme provoque le refus attendu avant toute registration.
5. Le refus du garde M04 empêche la création du scope et l'appel du binder.
6. L'absence de CAS refuse avant toute registration.
7. Le caller ne peut pas fournir `scope` à l'interface M04.

## Challenge et limites

Cette composition réduit une incertitude d'interface : les deux fragments candidats s'emboîtent dans le témoin borné, et le CAS M06 protège bien le remplacement d'entrée simulé **après** la capture de l'entrée possédée. Elle ne démontre pas :

- le registre Hermes natif, son verrou réel, ses alias, son overlay de session en runtime, ni une concurrence multi-thread/processus ;
- l'atomicité entre `register()` et le premier `snapshot_registration()` : les méthodes natives prennent des verrous séparés, et M06 relève le risque d'un acteur de même scope qui réenregistre le même handler/schema avant la première capture. Ce contre-exemple reste à traiter par le propriétaire M06 ; ce témoin ne le rejoue pas ;
- l'import du package complet, les tests maintenus M04/M06, le transport HTTP/GitHub, un reader réel ou un dispatch modèle ;
- l'API producteur M03 branchée au Supervisor. Le callback M04 est un garde synthétique dans ce test ; origine de requête et `objective_version` restent non liés ;
- une permission réelle, un STOP OS, une admission de projet, une atomicité avec effets distants, une activation ou une utilisation produit.

Les branches M04, M06 et M03 restent divergentes et non fusionnées. `main` conserve `BLOCK_M04_UNIQUE_REGISTRY_SCOPE_NOT_PROVIDED` tant que le candidat M04 n'est pas revu/intégré et testé contre le binder natif. Le candidat M03 `Store.scope_for_lease()` reste séparé : `Supervisor.admit_next()` n'exporte pas la claim exacte et `Supervisor.cycle()` ne la transmet pas à M04. M06 conserve `BLOCK_M03_SUPERVISOR_WIRING_NOT_PRESENT`, `UNKNOWN_REQUEST_ORIGIN_AND_OBJECTIVE_VERSION` et `PARK_NATIVE_BINDER_CAS_COMPOSITION`.

## Décision et prochaine action

- `PASS_SCOPE_R07_M04_CONTROLLER_M06_CAS_SOURCE_COMPOSITION_7_OF_7` — portée source-fragment avec contrôleur et registre simulés uniquement.
- `PARK_NATIVE_HERMES_BINDER_EXECUTION` — ne pas lancer le binder natif sans admission DEV synthétique distincte et revue M06 de cette composition exacte.
- `KEEP_BLOCK_M03_SUPERVISOR_WIRING_NOT_PRESENT` / `PARK_M03_M04_HANDOFF_PENDING_M04_ACCEPTANCE_AND_TRUSTED_ORIGIN` — le candidat M03 `Store.scope_for_lease()` existe sur une branche non-main, mais le Supervisor ne transmet toujours pas la claim exacte au consommateur M04 ; M04 doit accepter explicitement le callback ou une alternative typée. L'origine de requête et la version d'objectif restent des exigences distinctes.
- Après ces prérequis seulement : recette du package exact, binder via le registre Hermes épinglé, CAS, overlay et cleanup sur registre réel ; puis revue indépendante. Pas de rebase, PR, merge ou promotion demandés par ce reçu.

C2 reste `STOP/NON_EXECUTED` ; N4/N5 restent `BLOCK`. Aucun code produit, `main`, `ETAT.md`, PR, skill actif, permission, credential, modèle, runtime, service, coût, Oracle, Quant, projet réel, installation, déploiement, activation ou STOP n'a été modifié.
