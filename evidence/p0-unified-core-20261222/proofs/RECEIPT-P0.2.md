# RECEIPT — P0.2 (Sécurité locale isolée, 22 décembre 2026)

- **Guide appliqué** : `docs/RELAIS-JARVIS.md` + `docs/controle_relais.py` @ `d6e2650cc6c547608e9bb3287ac80367c157327d`.
- **Objectif** : sécurisation locale STOP/expiration après effet avant reçu, suppression des couplages/réactivations Quant et du modèle historique `gpt-oss` par défaut, zéro exécution de script opérationnel.
- **Base** : P0.1 `integration/p0-unified-core` @ `0239995c4c047295dfbb6122d297eaa48db83064` (base initiale `main` @ `59367f6c6a3cadddf992d74905106cf8aca771a3`).
- **Candidat local** : `integration/p0-unified-core` @ `1f229abd4afa288120a1293cc0056b80f29b1112` (`/home/antigravity/jarvis-p01-workcopy`), 11 fichiers modifiés/ajoutés (`+594 / -383`).
- **Sources réutilisées** (`manifest-p02.json`) : PR `#116` @ `dde5a516` (`deploy/oracle_stage.sh`), PR `#119` @ `f4c36be9` (`deploy/oracle_m01_repair.sh`), PR `#96` @ `56ce8c28` (`deploy/hermes/{oracle_qwen_gate.sh,oracle_qwen_repair.sh,README.md}`, `tests/test_legacy_m02_quant_runners.py`).
- **Modifications locales** :
  - `deploy/oracle_m02_stage.sh` : remplacement `restore_timer` / `systemctl stop|start` par `assert_quant_units_inactive`.
  - `deploy/systemd/jarvis-oracle.service` : suppression `After=/Requires=quant-local-model.service` (au-delà du `Requisite=` de `#101`), passage explicite `--model ${JARVIS_MODEL} --model-port ${JARVIS_MODEL_PORT}`.
  - `jarvis/oracle_wake.py` : retrait de `MODEL="gpt-oss-10.2b-q4-k-m"`, ajout `RETIRED_MODELS` + `resolve_model_config()` + flags `--model`/`--model-port`.
  - `jarvis/core.py` : définition explicite `LOCAL_READONLY_IDEMPOTENT_OPS = frozenset({"sha256", "line_count"})` ; toute opération non idempotente/inconnue expirée passe en `BLOCK` (`EXPIRED_EFFECT_OUTCOME_UNKNOWN`, `generation + 1`).
  - `tests/test_p02_local_security.py` : 6 tests synthétiques/simulés (0 exécution opérationnelle).
- **Artefacts récupérables** (`/home/antigravity/jarvis-p01-proofs/`) :
  - `p02-delta.patch` (SHA-256 `f5c1c7ec72d19ed43e1df6d963c7fbec4d0ff225aa1eadb3c28ca47b882075e3`)
  - `p02-cumulative.patch` (SHA-256 `547a132f8ccd6406f12824fc84c8de40a00b78acf0ed98132a3ae1a7c0185ab2`)
  - `candidate-p02.log`, `candidate-p02.summary.json`, `controle-relais-p02.log`, `p02-governance.log`, `manifest-p02.json`.
- **Dépôts originaux** : `JARVIS` (`main` @ `59367f6c`, propre) et `JARVIS-recette` (`Claude` @ `f828e52d`, propre) intacts.

## Résultats & preuves
- **Suite complète isolée** (`env -C`, `python3 -I -B`, `JARVIS_M03_TEST_LEGACY_CORE=.../jarvis-p01-basecopy/jarvis/core.py`) : **`P02_RC=0`**, **89/89** fichiers découverts, `bad_origins={}`, **703 tests : 691 PASS, 0 FAIL, 0 ERROR, 12 SKIPPED** (exactement les 9+3 Hermès natifs).
- **`controle_relais.py`** (vs P0.1 `candidate-0239995c-r2.log`, `--base-rc 0 --candidate-rc 0`, 10 `--require`) : **`CTRL_P02_RC=0`**, `COMPARAISON_OK base=693 candidat=703 réussis=691 ignorés=12 ajoutés=10 disparus=0 nouveaux_ignorés=0`.
- **Gouvernance** : **`GOV_RC=0`**, `PASS` (ancien schéma 9 rôles / 10 skills, lot P0.4).
- **Contre-exemples couverts (`ok`)** : expiration documentaire après effet avant reçu (+ redémarrage), STOP après effet avant reçu (+ redémarrage, ordinaire & doc), expiration tâche RO idempotente vs op inconnue (`BLOCK`), zéro référence Quant active dans systemd, stub `systemctl` `assert_quant_units_inactive` (0 si `inactive`, 2 si `active`/`activating`/`failed`/erreur), refus modèle absent ou `gpt-oss` retiré et port invalide, plus les 4 tests `#96` et les régressions P0.1 (`test_withdraw_alpha_preserves_beta_with_identical_counters`, `test_exact_revision_refused_before_blob_read`, `test_kills_child_on_observed_stop_with_and_without_stdout_eof`).

## Limites & risques restants
- **Revue indépendante absente** (même fil).
- Aucune exécution Oracle/Quant/J1/Mac (`OUTCOME_UNKNOWN_NO_RESUBMIT` maintenu sur J1), aucune qualification Hermès native (12 skippés), aucune recette A→B.
- `jarvis/model.py` conserve encore sa branche interne `gpt-oss` (testée par `test_gptoss_contract.py`, à décider lors du lot M02/P1.1) ; `deploy/oracle_*.sh` conservent leur vérification de présence d’un `MODEL_PID` (logique historique de stage, non exécutée).
- `check_governance.py` reste sur l’ancien schéma (lot P0.4) et la course `write_text()` dans `test_m04_transport_boundaries.py:212-222` demeure.
- Persistance cloud non garantie.

## Prochain geste
Validation de P0.2 et éventuel **GO P0.3** (raccordement local `#131` restitution M05 + règle M02 `#138` + fermeture faille `CALQUE` sur une seule base SQLite, avec test décisif local `A → B`).
