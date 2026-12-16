# Transverse — challenge de la normalisation A/B dans la proposition Hermes M02

Date : 16 décembre 2026

**Verdict :** `PASS_SCOPE_SOURCE_DERIVED_NORMALIZATION_CHALLENGE` / `FINDING_NORMALIZATION_ONLY_IN_TEST_WRAPPER` / `BLOCK_ADAPTER_NORMALIZATION_NOT_IMPLEMENTED` / `PARK_PROVIDER_DIALECT`.

## Identités exactes

- Base de la revue evidence-only : `main@f3f1c4965eabdac48a66733b788e15cf46f271a7`.
- Proposition M02 : branche `m02-review-hermes-schema-portability-20261216`, commit `f7c491720b985e2ab395ac95418b0c70fc94d6be`, base historique `95fd80f21344ae825bf3ede04762ec0ef7a67ac0`. Au contrôle, 1 commit ahead / 33 behind main courant ; aucun rebase.
- Reçu de proposition : blob `ba5d310945a56fbbade0d16e51713500839fb8fc`.
- Adaptateur `tools/m02_pilot_hermes_tool.py` : blob main et snapshot `9915f0166dcf2ce071934efd09fc3cf40903a6bc`.
- Référence `tools/m02_pilot_reference.py` : blob main et snapshot `1b3de15cbc139af4231f41b84dd816100250bad7`.
- Probe de proposition : blob `7a77d7662564b28571d76c17f7b47ff29515530c`.
- PR #98 reste OPEN/DRAFT, HEAD `2744335c606b4fc215f32ecb081bf0d2f8f60505`. Aucun changement de PR98 par ce lot.

## Fait source

Le handler exact de l'adaptateur appelle directement `parse_pilot_json(json.dumps(args["tasks"], ...))`. Le parseur de référence exact exige l'ordre `["A", "B"]`. Le handler ne normalise pas l'ordre avant l'appel.

Dans le probe de portabilité, la fonction `normalized_handle(args)` trie les tâches par `id` puis appelle `adapter.handle(normalized)`. La normalisation est donc dans le wrapper de test, pas dans `m02_pilot_hermes_tool.py`. Le schéma proposé avec `contains` est construit sur une copie de `adapter.SCHEMA["parameters"]` dans `make_common_schema()` ; il n'est pas ajouté au schéma enregistré par l'adaptateur source.

Le reçu M02 dit explicitement qu'aucun patch source n'a été appliqué. Ce challenge ne traite donc pas la proposition comme un correctif déjà intégré ; il vérifie uniquement ce que les tests démontrent réellement.

## Test exécuté

Le reproducer source-derived `repro.py` reprend les fonctions exactes de validation/référence, le comportement exact de `handle()` et le wrapper de normalisation, avec les blobs épinglés ci-dessus.

Environnement : CPython 3.13.5, scratch isolé.
- `py_compile` : PASS.
- Entrée nominale réelle `[A,B]` passée directement au handler : `REFERENCE_ONLY`, décision `B`.
- Entrée inversée `[B,A]` passée directement au handler : `BLOCK_INVALID_INPUT`.
- La même entrée inversée passée au wrapper de test : `REFERENCE_ONLY`, décision `B`.
- Dans les trois sorties, `execution_authorized=false` ; `promotion=false`.
- Reproducer : exit 0, résultat `PASS_NORMALIZATION_EXISTS_ONLY_IN_TEST_WRAPPER`.

Journal : `terminal.log`, SHA-256 `fd8f7b6d8f3510b3afbae94ef980e1df889dde76511ed4e24f32f1968f5c7d50`. Reproducer blob `9bb6d9402aebe4d526ac7c4d77a5dd023958d34a`, SHA-256 `00336efec18689cb4e52715c7c3009f82cd6ccdc3c0ce22314ead439d9a2704a`. Pins complets : `source-pins.json`.

## Conclusion et limites

**Fait :** le wrapper proposé accepte `[B,A]` parce qu'il le trie avant l'appel. L'adaptateur source épinglé, appelé directement avec les mêmes arguments, refuse cette entrée.  
**Finding :** le test 5/5 démontre la normalisation du wrapper, pas celle du handler réellement enregistré. Le statut `PASS_SCOPE_ADAPTER_NORMALIZATION_FIXTURE` ne doit pas être interprété comme une qualification du code adaptateur.  
**Décision :** conserver la proposition comme proposition, mais `BLOCK_ADAPTER_NORMALIZATION_NOT_IMPLEMENTED` tant que le titulaire n'a pas soit intégré la normalisation dans `handle()`, soit explicitement abandonné l'ordre non sémantique et aligné le schéma. Ajouter une régression appelant directement `adapter.handle([B,A])`, sans wrapper intermédiaire.

Le dialecte réellement pris en charge par le fournisseur Hermes reste UNKNOWN ; les validateurs Draft 7 / 2020-12 du scratch ne prouvent pas le comportement du fournisseur ni du registre natif. Aucun runtime Hermes/Qwen, modèle, réseau, Oracle, Quant, projet réel, droit, C2, STOP, coût, service ou activation n'a été sollicité.

Aucun code M02, PR98, main ou ETAT.md modifié. M02 conserve le code, le contrat et l'intégration ; Transverse ne modifie pas sa branche.