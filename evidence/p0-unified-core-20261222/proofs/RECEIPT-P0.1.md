# RECEIPT — P0.1 (Reprise & contrôle relais, 22 décembre 2026)

- **Guide appliqué** : `docs/RELAIS-JARVIS.md` + `docs/controle_relais.py` @ `d6e2650cc6c547608e9bb3287ac80367c157327d` (`JARVIS-recette`, branche `handoff/jarvis-20261222`), `controle_relais.py` SHA-256 `daff74ff05d343b8503e83650b6837654349781bb543d441e9381fdc52dd5b4a`.
- **Objectif** : contrôler intégralement l'intégration locale DEV P0.1 (`#140` retrait + `#144` multi-projets + `#143` révision exacte + fermeture `dev/` transitive) sans modification produit, sans push, sans P0.2, sans J1/Oracle/Quant/Mac.
- **Base** : `main` @ `59367f6c6a3cadddf992d74905106cf8aca771a3` (`/home/antigravity/jarvis-p01-basecopy`, `jarvis/core.py` blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`).
- **Candidat local** : `integration/p0-unified-core` @ `0239995c4c047295dfbb6122d297eaa48db83064` (`/home/antigravity/jarvis-p01-workcopy`), 83 fichiers (`+16 366 / -61`).
- **Artefact récupérable** : `/home/antigravity/jarvis-p01-proofs/p01-59367f6c-to-0239995c.patch` (SHA-256 `7ccb94625cb3e1f36e7ce1806461b350670d5978deef0fc49e7b3c3e4b8b76de`, vérifié identique à `p01-diff.sha256`). Manifest des 82 fichiers reportés : `manifest.json` (+ `tests/test_p01_withdrawal_multiproject_regression.py`).
- **Dépôts originaux** : `JARVIS` (`main` @ `59367f6c`, propre) et `JARVIS-recette` (`Claude` @ `f828e52d`, propre), inchangés.

## Commandes, codes retour et journaux conservés

1. **Premier échec de référence (conservé)** : `baseline-59367f6c.log` (`rc=1`, `439 PASS / 1 ERROR / 12 SKIPPED` sur `452`) — `test_kills_child_on_observed_stop_with_and_without_stdout_eof (eof=True)` (`ValueError` sur `marker.read_text()` vide pendant I/O parallèle).
2. **Diagnostic de temporisation (séquentiel, sans charge parallèle)** : `timing-check-v2-base.log` = **5/5 PASS** (`59367f6c`), `timing-check-v2-candidate.log` = **5/5 PASS** (`0239995c`). Cause racine confirmée : `tests/test_m04_transport_boundaries.py:212-222` utilise `Path.write_text()` non atomique alors que le parent surveille `marker.exists()`. (Un premier script sans `tests/` dans `sys.path` avait échoué au chargement, journaux conservés dans `timing-check-{base,candidate}.log`.)
3. **Run séquentiel sans `env -C` (erreur d'invocation conservée)** : `base-59367f6c-clean.log` (`rc=1`, 2 fails `test_m01_*`), `candidate-0239995c-clean.log` (`rc=1`, 9 fails), `controle-relais-p01.log` (`rc=2`).
4. **Runs propres comparables (`env -C <copie>`, `python3 -I -B`, `JARVIS_M03_TEST_LEGACY_CORE=/home/antigravity/jarvis-p01-basecopy/jarvis/core.py`)** :
   - Base `59367f6c` : `base-59367f6c-r2.log`, **`BASE_RC=0`**, 62/62 fichiers découverts, `bad_origins={}`, **452 tests : 440 PASS, 0 FAIL, 0 ERROR, 12 SKIPPED** (9+3 Hermès natifs).
   - Candidat `0239995c` : `candidate-0239995c-r2.log`, **`CAND_RC=0`**, 87/87 fichiers découverts, `bad_origins={}`, **693 tests : 681 PASS, 0 FAIL, 0 ERROR, 12 SKIPPED** (mêmes 12 Hermès natifs ; les 2 tests `LEGACY_BLOB` `test_legacy_stop_upgrade` et `test_m03_legacy_stop_audit` **PASS**).
5. **Comparateur `controle_relais.py --p01`** : `controle-relais-p01-r2.log`, **`CTRL_RC=2` (`A_VERIFIER`)** — exactement **2 identités renommées** par PR `#140` dans `tests/test_core.py` (passant de l'ancien comportement `PENDING`/re-claim au comportement sûr `BLOCK`/`STOP_EFFECT_OUTCOME_UNKNOWN`) :
   - `test_core.CoreTests.test_T10_global_stop_durable_revokes_fence` → `test_core.CoreTests.test_T10_global_stop_quarantines_ambiguous_lease` (`ok`)
   - `test_core.CoreTests.test_T10_project_stop_does_not_stop_others` → `test_core.CoreTests.test_T10_project_stop_quarantines_ambiguous_lease_without_stopping_others` (`ok`)
   - `ADDED=243`, `NEW_SKIPS=[]`, `REMOVED_SKIPS=[]`.
6. **Gouvernance** : `integrated-governance.log` (`rc=0`, `PASS` sur l'ancien référentiel 9 rôles / 10 skills de `main`, à aligner en P0.4).

## Contre-exemples & couverture critique confirmés `ok`
- `test_m03_document_withdrawal.py` : 7/7 `ok`.
- `test_m04_exact_tool_revision.py` : 4/4 `ok`.
- `test_p01_withdrawal_multiproject_regression.py` : 4/4 `ok` (retrait Alpha + préservation Bêta à compteurs 7/19 identiques, 1 tentative chacun, 0 recalcul, STOP quarantaine, refus révision avant `_blob`, réemploi `two_project_advice_schedule_fixture`).
- `test_kills_child_on_observed_stop_with_and_without_stdout_eof` : `ok` dans `base-59367f6c-r2.log` et `candidate-0239995c-r2.log` (+ 5/5 sur chaque version).

## Limites & risques restants
- **Revue indépendante absente** (contrôle réalisé dans le même fil).
- Aucune qualification Hermès native (12 tests skippés), aucune recette A→B ni Oracle/iPhone, aucune action P0.2/Quant/J1 (`OUTCOME_UNKNOWN_NO_RESUBMIT`).
- Persistance cloud non garantie (artefacts locaux dans `/home/antigravity/jarvis-p01-workcopy` et `/home/antigravity/jarvis-p01-proofs/`).
- `test_m04_transport_boundaries.py:212-222` reste sensible au timing (`write_text` non atomique).
- `tools/check_governance.py` reste sur l'ancien schéma (9 rôles / 10 skills, lot P0.4).

## Prochain geste
Validation humaine de P0.1 et éventuel GO explicite pour **P0.2** (sécurité locale STOP/expiration/idempotence + revue anti-Quant `#101`/`#116`/`#119` et `oracle_wake.py`, sans exécution réelle).
