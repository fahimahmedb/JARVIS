# Reçu P0.4r — Corrections de revue adversariale (I1–I5, M1, M4, M6)

- **Statut** : `VERT DEV` (DEV local isolé uniquement, zéro push, zéro Oracle/Quant/J1/Mac, zéro dépense)
- **Base `main`** : `59367f6c6a3cadddf992d74905106cf8aca771a3`
- **Parent P0.4** : `784b46d35accb884a5ea8e4eee1ec3ba1ce56623`
- **Commit local P0.4r** : `36c53c60a00909a7ab0618d6eee3cff3776225c4` (branche `integration/p0-unified-core` dans `/home/antigravity/jarvis-p01-workcopy`, non publié)
- **Source de la revue** : `/home/antigravity/jarvis-p01-proofs/REVIEW-ADVERSARIAL-P01-P04.md` (SHA-256 `106538666806258221a8bb6415da6b45d8d686c78cdb4453019ed9d3fc314801`) — **revue adversariale fraîche par sous-agent read-only isolé dans la même session** (non équivalente à une revue humaine ou externe indépendante).
- **Reçus historiques** : `RECEIPT-P0.1..P0.4.md` conservés intacts sans modification.

## Fermeture des constats (`I1–I5`, `M1`, `M4`, `M6`)

| ID | Constat | Correction vérifiée |
| --- | --- | --- |
| `I1` | `RETIRED_MODELS` sensible à la casse/préfixe/variante dans `jarvis/oracle_wake.py` | Ajout de `RETIRED_MODEL_FAMILIES = frozenset({"gpt-oss"})` et `is_retired_model()` (strip + lower + famille) ; 8 variantes + `JARVIS_MODEL=GPT-OSS-10.2b-q4-k-m` refusées (`HISTORICAL_MODEL_RETIRED`) dans `tests/test_p02_local_security.py`. |
| `I2` | Scripts `deploy/oracle_{stage,m01_repair,m02_stage}.sh` encore couplés à `quant-local-model.service` et `gpt-oss-10.2b-q4-k-m` (précision apportée par rapport à `RECEIPT-P0.2.md:29`, qui ne mentionnait que `MODEL_PID`) | Ajout immédiat fail-closed `exit 2` (`BLOCK_LEGACY_QUANT_GPTOSS_STAGE_RUNNER`) juste après `set -Eeuo pipefail` dans les 3 scripts ; exécution directe simulée testée (`rc=2`, zéro appel `sudo`/`systemctl`). Note : `tools/oracle_decision_benchmark.py` et `tools/verify_oracle_m01.py` restent des outils historiques non invoqués. |
| `I3` | Contournements AST `gpt-oss` (`os.environ.get`, `add_argument`, concat `+`, f-string, constante non utilisée) | Parcours AST complet de `jarvis/oracle_wake.py` avec `_eval_const_str()` ; `gpt-oss` interdit hors assignations top-level `MODEL_REFUSAL_CONSTANTS` + vérification qu'au moins une constante est lue dans une fonction. |
| `I4` | Angles morts systemd anti-Quant (`Also`/`PartOf`/`ExecStart*`, unités `quant-*`, `.timer`/`.conf`/drop-ins, commentaire en continuation `\`) | Scan récursif `*.service`, `*.timer`, `*.socket`, `*.target`, `*.conf` sous `deploy/systemd/`, ignore des commentaires même en continuation `\`, 20 directives interdites, rejet de tout token `quant-`/`/quant-`. |
| `I5` | Précision sur `RECEIPT-P0.3.md:32` : le HTML rendu par PR `#131` omet intentionnellement `task_id`, `receipt_sha256` et coordonnées `E01..E04` ; `expected_receipt` est passé au harnais `Grant` | Vérification explicite côté serveur B ajoutée dans `tests/test_p03_local_a_to_b_journey.py` (`read_result` + `advice_for_current` authentifient `task_id`, `receipt_sha256` et citations `E01..E04`, `ligne>=1`, `constat=="PASS"`), tandis que le HTML consommateur reste sans fuite d'IDs internes. |
| `M1` | Scan secrets sensible à la casse, symlinks cassés, `.envrc`, copies `.bak` | `_is_forbidden_secret_filename()` insensible à la casse, scan `is_file() or is_symlink()`, couvre `.envrc`, `id_*.*`/`.bak` (hors `.pub`), `*.pem.bak`/`*.key.bak`. |
| `M4` | `jarvis/core.py:837` omettait `EXPIRED_EFFECT_OUTCOME_UNKNOWN` dans `run_once()` | Ajouté dans l'ensemble des raisons de quarantaine de `run_once()`. |
| `M6` | Frontmatter `SKILL.md` sans vérification de début de fichier | Exige désormais `raw_text.startswith("---\n")`. |

Constats mineurs non modifiés (hors risque matériel DEV) : `M2` (tautologie inoffensive `native_release.py:105`), `M3` (`time.time()` en dur dans `native_release.py`), `M5` (couverture partielle de routes secondaires `SingleResultSurface`), et mentions mineures de traçabilité `RECEIPT-P0.1/0.3/0.4` (la présente pièce fait foi pour P0.4r).

## Vérifications exécutées

1. **`tools/check_governance.py`** : `PASS governance: 9 roles, 11 skills, 13 lot IDs, 5 ADRs, 3 evidence SHA256, relative links, secret/quant/model guards` (`rc=0`).
2. **Suite complète isolée et séquentielle (`candidate-p04r.log`)** : `714` tests (`702` OK, `0` FAIL, `0` ERROR, `12` SKIPPED Hermès natifs habituels, `91/91` fichiers découverts, `bad_origins={}`, `rc=0`, `495,656 s`).
3. **`controle_relais.py` (`candidate-p04-r2.log` → `candidate-p04r.log`)** : `COMPARAISON_OK base=713 candidat=714 réussis=702 ignorés=12 ajoutés=1 disparus=0 nouveaux_ignorés=0` (`rc=0`).

## Preuves et empreintes SHA-256

- `/home/antigravity/jarvis-p01-proofs/p04r-delta.patch` : `2a3d4c7f5c3dfa5bbb830e3c382315d24557da6237b31cde058a14d73f1a50b3`
- `/home/antigravity/jarvis-p01-proofs/p04r-cumulative.patch` : `6b85b3afe3c5bdafbd0d18320d4f4d5740e93da8d7456288bc1201a114624c04`
- `/home/antigravity/jarvis-p01-proofs/candidate-p04r.log` : `b72ba45c5176a5e06780b2c2ab39e90045f1c487d9dfed7b2bd61ac9a8e5ddcd`
- `/home/antigravity/jarvis-p01-proofs/candidate-p04r.summary.json` : `cdda3056e919e8893461f79f31fee2c672fb81061e238394f5ea7a9f4ee48467`
- `/home/antigravity/jarvis-p01-proofs/controle-relais-p04r.log` : `dc8c0a93c4a9f5cffd52346b05ccc6f62c7b8994b41da5b27be57009a3201047`
- `/home/antigravity/jarvis-p01-proofs/p04r-governance.log` : `3a208a54940fa95a3f44c9d2a26052c2f1fcc7fcfb2c096d6d5e6c4655d3b9ef`
- `/home/antigravity/jarvis-p01-proofs/REVIEW-ADVERSARIAL-P01-P04.md` : `106538666806258221a8bb6415da6b45d8d686c78cdb4453019ed9d3fc314801`

## Limites

- Qualification strictement `VERT DEV` locale sur fixtures synthétiques (12 skips Hermès natifs, ni Qwen, ni Oracle, ni iPhone, ni push GitHub).
- `OUTCOME_UNKNOWN_NO_RESUBMIT` maintenu sur J1 (`JARVIS-recette` jobs `157208670063` / `157224220916`).
- Revue humaine/externe indépendante non effectuée à ce stade (seule revue adversariale fraîche par sous-agent read-only dans la même session).
