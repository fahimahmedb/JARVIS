# M04 — revalidation du budget de pagination au main courant

**Verdict :** `PASS_SCOPE_M04_CURRENT_MAIN_SOURCE_INVENTORY` / `FINDING_PAGE_WALK_TEST_SNAPSHOT_STALE_BY_ONE_PAGE` / `NO_CHANGE_REQUIRED_CACHE_CAPACITY_AND_GET_BUDGET` / `PARK_PACKAGE_TESTS_PENDING_EXACT_CHECKOUT` / `BLOCK_REAL_ADMISSION_AND_CREDENTIAL_HANDOFF`.

## Pins et méthode

- Main exact observé : `aa98aeb31657c1f392218bf0474a173b94b52c9b` — `docs(M03): refresh sentinel evidence branch pins`.
- Tree Git exact : `7c63fa5781b51a6426d799bf43ff8f74340d5863`; arbre récursif non tronqué, 1 046 entrées.
- Sept fichiers récupérés au SHA exact ; chaque blob concorde avec l'entrée correspondante de l'arbre Git récursif : **7/7**.
- Calcul UTF-8 et pagination : pages de 16 384 octets, arrondi supérieur par fichier. Aucun test de transport ou de package n'a été exécuté dans ce lot.

## Inventaire vérifié

| Fichier | Blob Git | Octets UTF-8 | Pages |
|---|---|---:|---:|
| `MANDAT.md` | `7e70cc8ad2c11bf31135ba49f27c8f24862b2224` | 9 306 | 1 |
| `ROADMAP.md` | `5acf037462fd33c29af5c11c6bb14769a6a65a80` | 9 702 | 1 |
| `ETAT.md` | `b08ce95ab9304ae31132fc12ba6c0e4d8bf84eed` | 627 253 | 39 |
| `docs/oracle/reuse/CAPABILITES.md` | `292b90a097f14dd2f5811b6e38d1507a2f32f4c2` | 13 688 | 1 |
| `docs/lot-06/03_SFD.md` | `a870ee27a87c52ef059841e33320a7b4b483a857` | 1 219 | 1 |
| `evidence/lot-06/DELIVERY.md` | `01998dc3f3549690076524bd1a617465b5f13f19` | 559 | 1 |
| `evidence/lot-06/tests-focused.log` | `2dba354fc995cfc58b8f44f3fd752fc71442d236` | 565 | 1 |
| **Total** |  | **662 292** | **45** |

## Calcul vérifiable du budget GET

- Arbres de répertoires uniques traversés : **7**.
- Sans cache de documents : `45*4+7=187` GET.
- Avec cache vérifié et misses sérialisés : `7*4+7+(45-7)*2=111` GET.
- Marge sous le plafond de 128 : **17 GET**.
- Cache candidat : 1 MiB (1 048 576 octets). Le jeu courant représente 662 292 octets, soit 386 284 octets de marge.
- Le test de parcours de la branche candidate utilise encore un snapshot de 641 742 octets / 44 pages / 109 GET. Le main observé est à 662 292 octets / 45 pages / 111 GET : **+20 550 octets, +1 page et +2 GET**. Le cache reste sous 1 MiB et le budget reste sous 128, mais le test n'est plus à jour.

## Sujet candidat et limites

- Branche candidate : `m04/document-page-cache-budget-20261216` @ `da35163ead0fdb266ef05070213b86d96a9e3b87`.
- Source `jarvis/github_document.py` : blob `2f217d42895268b0c5db85541fe0c1342349d387`.
- Contrôleur `jarvis/m04_controller.py` : blob `b0c5134c6f6ba021173e894953e874b3056a29ab`.
- Test maintenu `tests/test_m04_github_reader.py` : blob `964c940cec453fbdd5fce01ed07bb42cbd5f5056`.
- Comparaison de la branche candidate au main exact : **37 ahead / 61 behind**, merge-base `a40c9a76508f0b7defc8661a3606370dad1afe4b`. Branche divergente ; aucun rebase, PR, merge ou promotion.
- Le test de parcours 44 pages / 109 GET a été ajouté mais demeure **NON EXECUTED** ; seuls les fragments de syntaxe avaient été compilés selon le reçu producteur. Le conteneur de cette session ne contient aucun checkout JARVIS, `.git` ou `pyproject.toml` ; seul `/mnt/data/JARVIS-reference.md` est présent.
- Le calcul porte uniquement sur le **nombre de GET**. Il ne prouve ni latence, ni respect du budget mural effectif, ni transport `gh`, ni runtime natif Hermes, ni couverture modèle complète. `model_coverage=EXCERPTS_ONLY` reste inchangé.
- La fermeture ELF/dépendances dynamiques (`PT_INTERP`, `DT_NEEDED`, `RPATH/RUNPATH`, `AUDIT/DEPAUDIT`, etc.) reste bloquante pour tout transfert réel de `GH_TOKEN`.

## Décision et suite

Aucune modification de code ou de test. Le recalcul ne change pas la faisabilité du cache : 662 292 octets restent sous 1 MiB et 111 GET restent sous le plafond de 128. En revanche, le test maintenu de parcours doit être rafraîchi de 44/109 à **45/111** avant de représenter le jeu source courant. **PARK** l'exécution des tests package jusqu'à disponibilité d'un checkout DEV exact et autorisé ; réconcilier alors le candidat avec le main courant et la garde ELF, exécuter `tests/test_m04_github_reader.py` et les régressions contrôleur/M04, puis obtenir la revue distincte applicable avant intégration.

`BLOCK_M04_SOURCE_READER_COMPATIBILITY`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, C2 `STOP/NON_EXECUTED`, N4/N5 `BLOCK` restent inchangés. Aucun vrai token, transport réseau du candidat, Oracle, Quant, projet réel, service, permission, coût, activation ou STOP n'a été utilisé/modifié.
