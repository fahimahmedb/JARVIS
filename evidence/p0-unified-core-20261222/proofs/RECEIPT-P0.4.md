# Reçu P0.4 — Gouvernance locale durcie & delta canonique P0.1–P0.4

- **Statut** : `VERT DEV` (gouvernance locale isolée uniquement, zéro push, zéro Oracle/Quant/J1/Mac, zéro dépense)
- **Base `main`** : `59367f6c6a3cadddf992d74905106cf8aca771a3`
- **Parent P0.3** : `23529b69144667688f476a631cb977527bd29966`
- **Commit local P0.4** : `784b46d35accb884a5ea8e4eee1ec3ba1ce56623` (branche `integration/p0-unified-core` dans `/home/antigravity/jarvis-p01-workcopy`, non publié)
- **Guide appliqué** : `fahimahmedb/JARVIS-recette` @ `d6e2650cc6c547608e9bb3287ac80367c157327d` (`docs/RELAIS-JARVIS.md`, `docs/controle_relais.py`)
- **Revue indépendante** : absente (même fil)

## Modifications (4 fichiers, `+526 / -33`)

1. `.gitignore` — récupéré exactement depuis `m01/local-secret-ignore-key-names-20261216` (`0f979e9d46c29e77a7cb4f785fe04c5378ad986c`, blob `4581b716cb328de4853e9114eea5d41e5fde75f6`).
2. `tools/check_governance.py` — tous contrôles historiques conservés + `check_governance(root)` + 11 skills (bijection `skills/*/SKILL.md` ↔ `skills/README.md`, dont `incident-response`), ADR monotones (`ADR-0001..ADR-0005`), liens relatifs top-level (`AGENTS.md`, `MANDAT.md`, `ROADMAP.md`, `README.md`, `decisions/README.md`, `docs/GOUVERNANCE_SOURCES.md`, `roles/*.md`, `skills/README.md`), règles `.gitignore` anti-secrets, scan noms secrets, garde systemd anti-Quant (continuations `\`, listes multi-valeurs, `OnFailure`/`OnSuccess`), garde AST modèle retiré `gpt-oss` dans `jarvis/oracle_wake.py`.
3. `ETAT.md` — ajout append-only (10 lignes, aucune ligne historique modifiée) du delta `P0.1–P0.4`.
4. `tests/test_p04_governance.py` — 5 tests incluant contre-exemples négatifs (skill non indexé, frontmatter cassé, liens cassés, SHA altéré, trou ADR, `Requires` continué & `OnFailure` Quant, défaut `gpt-oss`, 13 chemins ignorés vs 7 autorisés par `.gitignore`, fichiers `.env`/`id_ed25519` dans l'arbre, présence du delta dans les 60 dernières lignes de `ETAT.md`).

## Vérifications exécutées

1. **`tools/check_governance.py`** : `PASS governance: 9 roles, 11 skills, 13 lot IDs, 5 ADRs, 3 evidence SHA256, relative links, secret/quant/model guards` (`rc=0`).
2. **`tests/test_p04_governance.py`** : `5/5 OK` en `0,736 s` (`rc=0`).
3. **Suite complète isolée P0.4 — passage 1 (`candidate-p04.log`, conservé)** : `713` tests (`700` OK, `12` SKIPPED, `1` erreur timeout transitoire 20 s sur `test_pilot.PipelineTests.test_live_scheduler_discovers_new_git_commit_and_stop`, fichier non modifié ; rejoué isolément : `ok` en `1,736 s`).
4. **Suite complète isolée P0.4 — passage 2 (`candidate-p04-r2.log`)** : `713` tests (`701` OK, `0` FAIL, `0` ERROR, `12` SKIPPED Hermès natifs habituels, `91/91` fichiers découverts, `bad_origins={}`, `rc=0`, `511,591 s`).
5. **`controle_relais.py` (`candidate-p03.log` → `candidate-p04-r2.log`)** : `COMPARAISON_OK base=708 candidat=713 réussis=701 ignorés=12 ajoutés=5 disparus=0 nouveaux_ignorés=0` (`rc=0`).

## Preuves et empreintes SHA-256

- `/home/antigravity/jarvis-p01-proofs/p04-delta.patch` : `afaac151229b88079ffb555d0ce8d746709f7b79f566a949f9dcb6db3807bd0f`
- `/home/antigravity/jarvis-p01-proofs/p04-cumulative.patch` : `51bc1df4f09cc01726d2a02663c96b54688aa96e7968410d376cc66e116c2020`
- `/home/antigravity/jarvis-p01-proofs/candidate-p04.log` : `0426b9396a112b9255d73cee62e7294a314aa3fca74ecdf7a4767b4caccb184f`
- `/home/antigravity/jarvis-p01-proofs/candidate-p04-r2.log` : `23229388b63a66d46c2e49d2529f7541724258440447820be2d163b367a9dbcf`
- `/home/antigravity/jarvis-p01-proofs/candidate-p04-r2.summary.json` : `d267820831ce4ae6b25cf2e3723994d5a03482eb63517ecfa076c212e9e43fa6`
- `/home/antigravity/jarvis-p01-proofs/controle-relais-p04.log` : `b1ba4aef9dc202cddf59f89e5a34790e048449e3eab610f0d8a87363b1e64783`
- `/home/antigravity/jarvis-p01-proofs/p04-governance.log` : `3a208a54940fa95a3f44c9d2a26052c2f1fcc7fcfb2c096d6d5e6c4655d3b9ef`
- `/home/antigravity/jarvis-p01-proofs/manifest-p04.json` : `e26ccc1f2eabdf1c3128f2025a5e60066b9e41af50f90e282ab16cd5e2fc3fc1`

## Limites et risques restants

- Validation strictement locale DEV (ni Hermès natif, ni Qwen, ni Oracle, ni iPhone, ni publication, ni revue indépendante).
- Le paquet hors ligne précédent (`jarvis-p01-p03-offline-23529b69.tar.gz`) couvre P0.1–P0.3 et ne contient pas encore P0.4 (`784b46d3`).
- `OUTCOME_UNKNOWN_NO_RESUBMIT` maintenu sur J1 (`JARVIS-recette` jobs `157208670063` / `157224220916`).
- Revue indépendante absente (même fil).
