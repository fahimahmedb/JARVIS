# M04 | Compatibilité du double local de registre pour le contrôleur M03

**Fixture uniquement.** Dans l'assemblage isolé de M03, matérialiser [ce fichier](test_m04_projection_controller.py.txt) sous `tests/test_m04_projection_controller.py`. Ne pas remplacer le test de la base non assemblée. Le double de registre à un seul fil simule une restauration par identité exacte (CAS) : il ne confère aucun droit, ne qualifie aucun registre natif et ne modifie aucun comportement de cache.

- Base `f4c015a33d55eaba33e0dae5d721d2738740f29a`, [test de départ](https://github.com/fahimahmedb/JARVIS/blob/f4c015a33d55eaba33e0dae5d721d2738740f29a/tests/test_m04_projection_controller.py) blob `c866f6f65bff21f01abed3d7513b81d9db1de047`. Projection Hermes du profil D04 blob `0fb21b03a364f84774ef4c25f3697fefb11547b9` ; Core M03 `06c80617c2ee1d2de9c1f59bbc0122cf47b5bf53`. Contrôleur M04, lecteur, modèle, mémoire et deux helpers de tests inchangés de la base.
- Du [test plus récent](https://github.com/fahimahmedb/JARVIS/blob/0368c7cc2661c09f43cd033e37a2e78dff332b5b/tests/test_m04_projection_controller.py) blob `a98b2df4a4f84367f0e97fc4d358eeb48ceea913`, reprendre exclusivement `restore_registration` et les deux tests d'absence de CAS et d'identité stricte de l'entrée. Les 30 lignes ajoutées au double et aux tests ne changent aucune ligne des attentes antérieures. Le cache plus récent n'étant pas dans l'assemblage, l'attendu reste **11 opérations locales simulées**, jamais 9.
- Nouvelle fixture `2d80d860959d7b30113b7a54cbfd0bf507c500c6`. CPython 3.12.16 ; Git et faux transport locaux, sans connexion ni modèle. Dans la copie isolée décrite dans [le témoin de lecture](README.md), modules de test côte à côte, `python3 -B -S -m unittest -v test_m04_projection_controller`.

Extrait du témoin négatif (le test de la base avec la projection du profil), puis résultat de la composition avec le double corrigé :

```text
jarvis.core.Refusal: NATIVE_DOCUMENT_CAS_UNAVAILABLE

----------------------------------------------------------------------
Ran 1 test in 0.121s

FAILED (errors=1)
RED=1
test_actual_local_children_current_projection_and_latch (test_m04_projection_controller.ControllerProjectionTests.test_actual_local_children_current_projection_and_latch) ... PASS_CURRENT_COMPOSITION_CHILDREN=11 HEAD=4 COMMIT=2 BLOB=2 TREE=3 ZERO_EXTRA_AFTER_REVOKE
ok
test_double_cas_requires_exact_entry_identity (test_m04_projection_controller.ProjectionTests.test_double_cas_requires_exact_entry_identity) ... ok
test_full_blob_checked_even_when_requested_page_is_unmodified (test_m04_projection_controller.ProjectionTests.test_full_blob_checked_even_when_requested_page_is_unmodified) ... ok
test_invalid_args_and_foreign_scope_never_call_projection (test_m04_projection_controller.ProjectionTests.test_invalid_args_and_foreign_scope_never_call_projection) ... ok
test_legacy_reader_pages_find_and_find_many (test_m04_projection_controller.ProjectionTests.test_legacy_reader_pages_find_and_find_many) ... ok
test_malformed_projected_results_fail_closed (test_m04_projection_controller.ProjectionTests.test_malformed_projected_results_fail_closed) ... ok
test_missing_cas_refuses_before_registration (test_m04_projection_controller.ProjectionTests.test_missing_cas_refuses_before_registration) ... ok

----------------------------------------------------------------------
Ran 7 tests in 0.661s

OK
```
