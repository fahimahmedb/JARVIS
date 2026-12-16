# M04 — inventaire des fixtures exécutables affectées par PR93

Date : 16 décembre 2026. Nature : lecture seule / inventaire statique, evidence-only.

**Verdict :** `PASS_SCOPE_M04_PR93_FIXTURE_IMPACT_INVENTORY` / `FINDING_NINE_MAINTAINED_TEST_MODULES_USE_SHEBANG_FIXTURES` / `PARK_FULL_SUITE_UNTIL_EXACT_COMBINED_CHECKOUT`.

## Identités exactes

- Dépôt : `fahimahmedb/JARVIS`.
- Snapshot `main` vérifié : `145d75fae0bf186dba8513878f3a77cf1e903da2`.
- PR93 candidate, non intégrée : `6f42db654c533fe81f876b175b77271d8364305e`.
- Guard PR93 : `jarvis/github_document.py`, blob `d264b858568b4c0dbaf33493d14448618c43ab6b`.
- Test PR93 : `tests/test_m04_executable_integrity.py`, blob `7ff2570c07cb5ba64891ffac9360be40d9b47f8d`.
- Le listing exact de `tests/` contient 26 fichiers `test_m04_*.py` sur main et 27 sur PR93. Les 26 fichiers communs ont les mêmes Git blob SHAs aux deux snapshots ; PR93 ajoute uniquement `test_m04_executable_integrity.py` dans cette famille.

## Règle du candidat et impact

Dans le blob PR93, `_trusted_executable` refuse explicitement les fichiers commençant par `#!`. Le constructeur `GhReadOnlyGet` appelle ce garde et refuse avec `GH_EXECUTABLE_UNTRUSTED` lorsqu'il retourne `None`. Cette protection est intentionnelle : le transport transmet `GH_TOKEN` à l'exécutable, et le candidat n'accepte donc que le binaire natif dans ce chemin.

Le test PR93 positif copie un exécutable natif (`/usr/bin/true`) ; il ne démontre pas la compatibilité des fixtures shell/Python déjà utilisées par les suites maintenues.

## Neuf modules maintenus concernés

| Fichier | Git blob sur main | Dépendance exacte de fixture |
|---|---|---|
| `tests/test_m04_controller.py` | `43f6e9932978bd11615ab3aac63110edcd11d27c` | lignes 24–30 : crée un script Python `#!` passé comme `gh` à `guarded_document_controller`. |
| `tests/test_m04_github_reader.py` | `a9bc739cba5fba73f6582f46c9c63b0e000487d9` | lignes 155–157 : `GhGetTests.executable` écrit un script Python `#!` ; plusieurs tests le passent à `GhReadOnlyGet`. |
| `tests/test_m04_live_owner.py` | `af91024a7d34d1575c4e4c9061585596451689e7` | lignes 46, 64–65 : faux `gh` Python `#!` ; même lorsque `_trusted_live_gh` est mocké, le constructeur `GhReadOnlyGet` applique le nouveau garde. |
| `tests/test_m04_cache_size_recovery.py` | `21013b2d8c70711ef943dba0432f8eaf2670b358` | lignes 120–132 : fixture shell `#! /bin/sh` passée à `GhReadOnlyGet`. |
| `tests/test_m04_controller_size_recovery.py` | `b66ce0aeb447189bcefd4687157b1fb298709522` | ligne 15 : réutilise `SizeRecoveryTests.setUp/process_fixture`, qui construit la fixture shell ci-dessus. |
| `tests/test_m04_mission_budget.py` | `d121edabb9377af46eea9ad3a157428781b7ae31` | lignes 81–93 : fixture shell `#! /bin/sh`, fournie à `guarded_document_controller`. Cette voie supplémentaire n'était pas listée dans le reçu d'inventaire partiel précédent. |
| `tests/test_m04_transport_boundaries.py` | `9403c5426c54dcf934203cf04a8487764fc3e7a4` | lignes 181–186 : réutilise `GhGetTests.executable` pour les tests du transport. |
| `tests/test_m04_head_drift_latch.py` | `98a717808ab0bd05e9416b3044074dfe0f35ab75` | ligne 18 : réutilise `ControllerTests` ; lignes 36–53 : modifie le script enfant de la fixture pour simuler le drift Git. |
| `tests/test_m04_projection_controller.py` | `c866f6f65bff21f01abed3d7513b81d9db1de047` | lignes 153–154 : réutilise `ControllerTests` et ses options `gh` pour exercer le contrôleur/projection. |

Les neuf modules ne sont pas neuf tests indépendants : plusieurs réutilisent des fixtures communes. La migration doit préserver leurs assertions de processus, réponses, budget, STOP, drift, récupération et projection ; remplacer seulement le format de fichier sans préserver ces comportements ne serait pas une recette valide.

## Autres modules inspectés

Les 17 autres fichiers M04 du snapshot ont été lus dans le même inventaire ; aucune chaîne directe ou héritée vers ces fixtures exécutables `GhReadOnlyGet` n'a été trouvée dans le périmètre inspecté :

- `test_m04_canonical_projection.py`
- `test_m04_common_page_cuts.py`
- `test_m04_cross_query.py`
- `test_m04_disjoint_coordinates.py`
- `test_m04_document_tool.py`
- `test_m04_find_intervals.py`
- `test_m04_find_semantics.py`
- `test_m04_hermes_bridge.py`
- `test_m04_known_line_end.py`
- `test_m04_literal_inclusion.py`
- `test_m04_native_worker.py`
- `test_m04_owner_document.py`
- `test_m04_partial_visible_witness.py`
- `test_m04_projection_intervals.py`
- `test_m04_reader.py`
- `test_m04_search_anchor.py`
- `test_m04_visible_witness.py`

## Méthode, tests et limites

- Répertoire `tests/` listé sur les deux SHA exacts ; 26/26 blobs communs comparés par identifiant Git, et 26 fichiers M04 maintenus lus sur main.
- Scan statique des créations de fichiers exécutables, shebangs, appels `GhReadOnlyGet`, `guarded_document_controller`, et réutilisations des classes de fixtures.
- **Aucun test automatisé exécuté dans ce lot.** Aucun checkout/package complet, `Popen`, transport, réseau, credential, modèle, projet réel, Oracle ou Quant exécuté.
- Le résultat est un inventaire statique borné, pas une preuve d'échec runtime des neuf modules. La preuve précédente de faisabilité du binaire JSON fixe 5/5 n'est pas rejouée et ne remplace pas ces suites.
- Aucun code produit, test, PR93, branche candidate, `ETAT.md`, permission, STOP, service, coût, installation, déploiement ou activation modifié.

## Décision et prochaine action

Conserver PR93 en DRAFT/non intégrée. Sur un checkout exact et autorisé combinant le candidat et les tests maintenus, migrer les neuf modules/chaînes vers des exécutables natifs ou un banc de test approuvé qui ne relâche pas la garde de production, en préservant chaque assertion originale ; exécuter ensuite la suite M04 complète (26 fichiers maintenus + le test d'intégrité PR93).

`BLOCK_LOCAL_CHECKOUT_ABSENT` demeure pour l'exécution complète. `BLOCK_M04_SOURCE_READER_COMPATIBILITY`, T03 `NON_EXECUTED` et T04 `BLOCK_REAL_M04_ADMISSION` restent inchangés. Aucun accès live ou projet réel n'est admis par ce reçu.
