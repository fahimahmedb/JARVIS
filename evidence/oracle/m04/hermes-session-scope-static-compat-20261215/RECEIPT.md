# M04 — compatibilité statique du scope de session avec Hermes v1.0.2

Date : 2026-12-15

Verdict : `PASS_SCOPE_STATIC_NATIVE_REGISTRY_API_AND_CONTEXT_PROPAGATION` / `NO_CHANGE_REQUIRED_STATIC_BINDING` / `UNKNOWN_NATIVE_RUNTIME_EXECUTION`.

Ce reçu isole la compatibilité des API et du contexte de session entre le binder M04 et le registre natif Hermes épinglé. Il ne qualifie ni l'exécution native, ni la couverture du modèle, ni une lecture de projet réel.

## Identités exactes

### JARVIS

- Dépôt : `fahimahmedb/JARVIS`
- Base main observée au début du lot : `d8197626e673ef6f91d9372c87bdf6d221765bf8`
- `ETAT.md` : blob `fac61e024d1d9bd26bf8fed90b5932a8b846a0b5`
- `docs/oracle/reuse/REUSE.md` : blob `de304955b8f0f118f48f8ae64f6d26c974ed876f`
- `jarvis/hermes_document.py` : blob `e77afaed5b0722eb708af82a577d1851cda19d8b`
- `jarvis/m04_controller.py` : blob `044a820bccb84ff87db9744c21e6953feddf1538`
- `tests/test_m04_hermes_bridge.py` : blob `785bccd8ab07f1b32a02e734fdbcb377da75e7b5`

### Hermes amont

`REUSE.md` épingle Hermes v1.0.2 au commit `750c82d8c6ea29fe0d431cd71d4baef86692eb64`.

- `tools/registry.py` : blob `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f`
- `agent/tool_executor.py` : blob `e94cc397f6688253036b3d2935c7e59bc5f405b1`
- `tools/context.py` : blob `c2dc13f0a12946b2cdfcc0045548dfb14aafdba4`
- `tools/calls.py` : blob `79bf9a7733e2b3cb90a476aca730400671137bb8`

## Contrat vérifié par lecture des sources épinglées

| Usage M04 | API Hermes au commit épinglé | Résultat statique |
|---|---|---|
| Ouvrir/fermer un scope de session | `session_tool_scope` et `current_session_tool_scope`, `tools/registry.py:30-45` | Compatible |
| Visibilité de l'overlay pendant la session | `_merged_tools`, `get_entry`, `_lookup`, `_snapshot_entries`, `get_tool_names_for_toolset`, lignes 577-630 | Compatible |
| Exposer le schéma enregistré | `get_definitions`, ligne 954 et suivantes, construit depuis `_snapshot_entries` | Compatible |
| Enregistrer dans un scope et borner le résultat | `ToolRegistry.register`, ligne 778 et signature suivante : `scope`, `max_result_size_chars`, `execution_timeout` | Compatible |
| Lire/retirer uniquement l'inscription locale | `snapshot_registration`, ligne 617 ; `deregister(name, scope=...)`, ligne 855 | Compatible |
| Appeler le handler depuis le dispatch standard | `tools/calls.py:354` délègue à `registry.dispatch` | Compatible |
| Conserver le ContextVar dans les workers | `agent/tool_executor.py:969` (séquentiel) et `:1444` (concurrent) utilisent `propagate_context_to_thread` | Compatible statiquement |
| Propager réellement le contexte | `tools/context.py:346-382` capture `contextvars.copy_context()` puis exécute `ctx.run(_inner)` | Compatible statiquement |

Côté M04, `bind_document_tool` utilise exactement ces surfaces : `jarvis/hermes_document.py:292-368`. Il vérifie le scope canonique, entre dans `native.session_tool_scope(scope)`, refuse les collisions, enregistre avec `scope` et les bornes, vérifie l'identité de l'entrée locale, exige `current_session_tool_scope() == scope` et le garde `is_running() is True`, puis ne retire que son propre handler.

## Challenge et contre-exemples

1. **Perte de ContextVar sur thread de travail.** Risque réel si le dispatch change de thread sans propagation : le handler M04 refuserait alors la lecture. Le chemin standard Hermes observé propage le contexte dans les deux voies (séquentielle et concurrente), via `propagate_context_to_thread`. Ce contre-exemple est donc couvert par le code épinglé pour ces deux voies ; ce n'est pas une preuve d'exécution sur le runtime installé.
2. **Appel après fermeture du binder ou dans un autre scope.** Le test natif M04 contient des cas de scope étranger et de handler échappé ; le binder refuse par son latch/scope. Le cycle de vie réel du caller doit néanmoins garder le contexte manager ouvert pendant toute la session agent.
3. **Contrôleur sans binding.** `guarded_document_controller` dans `jarvis/m04_controller.py:15-77` fournit `result_reader` et `running`, puis révoque le latch à la sortie ; il ne lie pas lui-même le tool natif. Le caller doit composer ce contrôleur avec `bind_document_tool` et maintenir le contexte autour de l'exécution agent. Le test M04 opt-in montre cette composition, mais aucun runtime agent réel n'a été exécuté ici.
4. **Dérive de version.** La compatibilité est démontrée par lecture des blobs au commit Hermes v1.0.2 épinglé dans REUSE. La version réellement installée sur un hôte/runtime reste `UNKNOWN`.

## Vérification réellement effectuée

- Relecture GitHub des blobs JARVIS et Hermes listés ci-dessus.
- Lecture des signatures et implémentations exactes des méthodes de scope, registre, dispatch et propagation.
- Concordance des noms/arguments utilisés par le binder M04 avec le registre natif au commit exact.
- Contrôle du test existant : `tests/test_m04_hermes_bridge.py` est explicitement opt-in (`M04_NATIVE_REGISTRY_TEST=1`) et demande le source Hermes épinglé sur `PYTHONPATH`. Il contient neuf scénarios natifs ciblés, dont dispatch/cleanup, scope, STOP, collision, exception cleanup et lecteur GitHub.
- **Aucun test natif n'a été exécuté dans ce lot.** Le checkout Hermes complet n'est pas disponible dans cet environnement ; aucun accès à un hôte JARVIS réel, aucun credential, réseau privé ou projet client n'a été utilisé.
- Aucun patch produit n'est justifié par cette vérification statique.

## Décision et limites maintenues

- `PASS_SCOPE_STATIC_NATIVE_REGISTRY_API_AND_CONTEXT_PROPAGATION` : les surfaces statiques nécessaires au binding sont compatibles avec le commit Hermes épinglé.
- `NO_CHANGE_REQUIRED_STATIC_BINDING` : aucun correctif de binder n'est justifié par les signatures/implémentations inspectées.
- `UNKNOWN_NATIVE_RUNTIME_EXECUTION` : le test opt-in doit encore être exécuté avec le source exact et l'environnement DEV effectivement admis.
- `BLOCK_M04_SOURCE_READER_COMPATIBILITY` reste ouvert : le bridge M04 expose toujours `model_coverage=EXCERPTS_ONLY`, les recherches bornées ne démontrent pas la découverte exhaustive de contradictions non anticipées.
- T03 reste `NON_EXECUTED` ; T04 reste `BLOCK_REAL_M04_ADMISSION`. La référence M06 n'est pas ouverte/reliée par ce reçu.
- PR93, PR86, PR94 et les branches d'autres rôles ne sont pas modifiées. `ETAT.md`, `MANDAT.md`, `AGENTS.md`, permissions, STOP, runtime, Oracle et Quant ne sont pas modifiés.
- Branche evidence-only : `m04/hermes-session-scope-static-compat-20261215`. Aucun PR, merge, activation ou promotion produit n'est demandé.

## Prochaine action utile

Quand un checkout Hermes exact et un environnement DEV autorisé sont disponibles, exécuter `M04_NATIVE_REGISTRY_TEST=1` avec le commit `750c82d8c6ea29fe0d431cd71d4baef86692eb64` sur `PYTHONPATH`, consigner le run complet et comparer le runtime installé à ce pin. Ne pas assimiler ce test à T03/T04 ou à une admission réelle.


## Publication et réconciliation après écriture

- Comment de coordination publié sur l'issue #21 : [#7752434720](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7752434720).
- Main au dernier contrôle après publication : `4946f8b36f0e70da9a375ca0c64e8b88f91b3ee7`; `ETAT.md` blob `2d26344a21da465fb377c34934095048f43b6423`.
- Comparaison depuis la base de ce reçu `d8197626e673ef6f91d9372c87bdf6d221765bf8` : 8 commits main ; chemins main modifiés = `ETAT.md`, `docs/oracle/m02/04_STRATEGIE_TESTS.md`, `evidence/oracle/m02/source-validity-review-20261215/RECEIPT.md`. Aucun des blobs M04/Hermes épinglés dans ce reçu n'est dans ce diff.
- Branche evidence-only : 1 commit en avance / 9 en retard sur le main actuel ; son diff depuis le merge-base reste un seul fichier, ce reçu. Pas de rebase/merge nécessaire pour préserver le point de preuve statique.
- PR93, lot séparé non touché : OPEN/DRAFT, HEAD `6f42db654c533fe81f876b175b77271d8364305e`, mise à jour observée le 2026-12-15 à 22:48:15Z. L'activité de l'ancien fil n'est pas directement observable ; aucune modification de sa branche ni de PR93 n'a été effectuée.

- Recontrôle final : main `fe951d10efac0f442b29e4e65c6918a864351c08`. Depuis la base `d8197626e673ef6f91d9372c87bdf6d221765bf8`, dix commits ont modifié uniquement `ETAT.md` et les artefacts M02 (`docs/oracle/m02/04_STRATEGIE_TESTS.md`, reçus M02). Aucun chemin M04, Hermes ou binder n'a changé. La branche evidence-only reste isolée ; son diff contient uniquement ce reçu. Pas de rebase/merge.
