# Reçu — challenge transverse de compatibilité des fixtures M04

Date : 2026-12-16
Statut : `PASS_SCOPE_STATIC_M04_FIXTURE_COMPAT_REVIEW` / `NO_CHANGE_REQUIRED_FOR_FIXTURE_DELTA` / `PARK_FULL_PACKAGE_TESTS_AND_INTEGRATION`.

## Identités exactes

- Main de base : `2899629177c218c760f2e353764dc4996dee3beb`.
- Candidat M04 : `m04/controller-m03-project-binding-20261216` @ `5ae667f920f9b87b2d24045b61520e4eb854ec7d`.
- Branche de compatibilité inspectée : `m04/controller-scope-fixture-compat-20261216-relay` @ `e32d8faa62870aabb6c5f76d92bf55e53bf11a20`.
- Reçu M04 : blob `da5bff7021be7ed3112527e9048d3952ab774135`.
- Contrôleur inchangé : `jarvis/m04_controller.py`, blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`.

## Réconciliation du delta

Comparaison candidat → branche relay : 6 commits en avance, 0 en retard, exactement six chemins :
- reçu, témoin et terminal evidence-only ;
- `tests/test_m04_controller.py`, blob `357711f6773cada5f5a484919bb03e4f1174881f` ;
- `tests/test_m04_controller_size_recovery.py`, blob `eba7bd5ff5f435ce9981d518fa1b503cf8bb5331` ;
- `tests/test_m04_mission_budget.py`, blob `9faf73a2296495c1a03f569c1b7bc83d62b0b526`.

Aucun changement du contrôleur produit ou de son contrat dans ce delta.

## Challenge du contrat

La signature exacte exige `m03_scope`. Le corps vérifie que la valeur est un tuple/liste d'au moins deux éléments et que l'élément 1 est une chaîne égale à `grant.project`. Les trois fixtures corrigées utilisent un littéral indépendant `["fixture-root", "synthetic-p"]`; les fixtures de grant ont `grant.project == "synthetic-p"`. Les trois appels ciblés sont donc compatibles avec la signature et la garde de liaison projet du contrôleur épinglé.

Les cinq fichiers exclus de l'inventaire M04 ont aussi été relus :
- `tests/test_m04_live_owner.py`, blob `af91024a7d34d1575c4e4c9061585596451689e7` ;
- `tests/test_m04_native_worker.py`, blob `322f2ad95006ffe884ec7ac3cac77f61269f422d` ;
- `tests/test_m04_hermes_bridge.py`, blob `785bccd8ab07f1b32a02e734fdbcb377da75e7b5` ;
- `tests/test_m04_transport_boundaries.py`, blob `9403c5426c54dcf934203cf04a8487764fc3e7a4` ;
- `tests/test_m04_github_reader.py`, blob `a9bc739cba5fba73f6582f46c9c63b0e000487d9`.

Aucun appel à `guarded_document_controller` ni occurrence de `m03_scope` dans ces cinq fichiers : aucune omission supplémentaire de ce mot-clé détectée dans ce périmètre.

## Limites et verdict

- Aucun contre-exemple de compatibilité statique trouvé pour les trois corrections de fixtures.
- `NO_CHANGE_REQUIRED_FOR_FIXTURE_DELTA` dans ce périmètre.
- Aucun test de package ou témoin M04 rejoué par Transverse. Le témoin auteur est réutilisé sans réattribution : il vérifie la liaison de signature/littéraux, pas le corps du contrôleur.
- La garde du contrôleur lie l'identifiant projet ; sa propre documentation précise qu'elle ne prouve ni fraîcheur du statut M03, ni STOP/quiescence, isolation credential ou admission. Le littéral synthétique n'est pas une preuve de scope réel.
- Les suites complètes `controller`, `controller_size_recovery`, `mission_budget`, `projection_controller` et `head_drift_latch` restent NON_EXECUTED sur le candidat relay. Pas de checkout complet, revue indépendante d'identité, merge, rebase ou promotion.
- M04 conserve la propriété du code, de la recette et de l'intégration. Aucune modification de branche M04, main, ETAT, permission, Oracle, Quant, credential, STOP, coût, runtime, activation ou projet réel.

Prochain geste : M04 réconcilie le delta test-only avec le candidat original, puis exécute les cinq suites sur un checkout exact et admis ; Transverse ne fusionne ni ne promeut.
