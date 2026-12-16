# M04 — addendum de fraîcheur du budget de pagination

Le reçu initial est épinglé au snapshot `aa98aeb31657c1f392218bf0474a173b94b52c9b`. Le main a depuis avancé ; ce complément actualise uniquement l'inventaire et le budget GET, sans rejouer le test de package.

## Snapshot main vérifié

- Main : `ae587e286d4b1861555806117b2f43929079608b` — `docs(M06): record latest F24 pin continuity`.
- Tree : `65e51b86931d4141197be993ddeb0eb03944ecf7`, arbre récursif non tronqué, 1 048 entrées.
- Sept blobs du jeu source vérifiés contre le tree exact : **7/7 concordants**.
- `ETAT.md` : blob `7f7dd7f169e818461dba2620df36e7de36154783`, 650 609 octets UTF-8, 40 pages de 16 384 octets.
- Les six autres sources conservent leurs blobs et tailles du reçu initial.

## Budget recalculé

| Mesure | Snapshot initial | Main actuel |
|---|---:|---:|
| Octets sources | 662 292 | 685 648 |
| Pages totales | 45 | 46 |
| GET sans cache | 187 | 191 |
| GET avec cache vérifié | 111 | 113 |
| Marge sous 128 GET | 17 | 15 |
| Marge sous cache 1 MiB | 386 284 | 362 928 |

Le jeu courant tient toujours dans le cache 1 MiB et sous le plafond de 128 GET. Le test candidat demeure à **641 742 octets / 44 pages / 109 GET** : par rapport au main actuel, il est désormais en retard de **43 906 octets, 2 pages et 4 GET**. Ce test n'a pas été rafraîchi ni exécuté dans ce lot.

## Branche candidate

- `m04/document-page-cache-budget-20261216` @ `da35163ead0fdb266ef05070213b86d96a9e3b87`.
- Comparaison au main exact : **37 ahead / 80 behind**, merge-base `a40c9a76508f0b7defc8661a3606370dad1afe4b`.
- Aucun rebase, PR, merge ou promotion.
- Checkout JARVIS absent de ce conteneur ; aucun test package, transport, latence, runtime Hermes ou couverture modèle complète exécuté. `model_coverage=EXCERPTS_ONLY` reste inchangé.

## Décision

`PASS_SCOPE_M04_CURRENT_MAIN_SOURCE_INVENTORY` / `FINDING_PAGE_WALK_TEST_SNAPSHOT_STALE_BY_TWO_PAGES` / `NO_CHANGE_REQUIRED_CACHE_CAPACITY_AND_GET_BUDGET` / `PARK_PACKAGE_TESTS_PENDING_EXACT_CHECKOUT`.

Prochaine action admissible : rafraîchir le test à **46 pages / 113 GET** sur le checkout DEV exact et autorisé, puis exécuter les tests maintenus et obtenir la revue distincte. La fermeture ELF/dépendances dynamiques reste bloquante pour tout transfert réel de `GH_TOKEN`. C2 `STOP/NON_EXECUTED`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, N4/N5 `BLOCK` inchangés. Aucun code, ETAT, permission, service, runtime, Oracle, Quant, projet réel, credential, coût, activation ou STOP modifié.
