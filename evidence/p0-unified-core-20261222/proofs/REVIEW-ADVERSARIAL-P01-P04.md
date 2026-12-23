# Revue adversariale fraîche (lecture seule) — P0.1–P0.4 (`784b46d3`)

> **Portée de l’indépendance** : revue adversariale exécutée par un sous-agent `research` isolé, en lecture seule et à contexte vierge, **dans la même session**. Elle ne remplace pas une revue humaine ou externe indépendante.

- **Cible** : `/home/antigravity/jarvis-p01-workcopy` (`integration/p0-unified-core` @ `784b46d35accb884a5ea8e4eee1ec3ba1ce56623`, base `main` `59367f6c6a3cadddf992d74905106cf8aca771a3`)
- **Preuves examinées** : `/home/antigravity/jarvis-p01-proofs/`
- **Date** : 2026-12-22

---

## Audit adversarial indépendant (lecture seule) — `integration/p0-unified-core` (`784b46d3`, base `59367f6c`)

Périmètre respecté : lecture seule, aucun réseau, aucune écriture, `evidence/` brut ignoré, `ETAT.md` lu uniquement sur sa fin (30 dernières lignes + `git diff` P0.4 de 10 lignes).

---

### 1. Constats classés par sévérité

Aucun défaut `BLOQUANT` démontré sur les invariants d'anti-double-effet et de quarantaine `STOP`/expiration de `jarvis/core.py`. En revanche, **5 constats `IMPORTANT`** (contournements réels des gardes P0.2/P0.4 et écart de preuve/restitution P0.3) et **6 constats `MINEUR`**.

#### `IMPORTANT`

- **I1 — Contournement trivial de `RETIRED_MODELS` (casse, préfixe, variante) dans `jarvis/oracle_wake.py`**
  - **Fichier / lignes** : `jarvis/oracle_wake.py:20, 28-30, 43` (et regex `MODEL` dans `jarvis/model.py:13`).
  - **Contre-exemple concret** (vérifié en mémoire) : `resolve_model_config()` fait une appartenance exacte sensible à la casse `if chosen in RETIRED_MODELS:`. Entrées **acceptées** (au lieu de `HISTORICAL_MODEL_RETIRED`) :
    - `"GPT-OSS-10.2b-q4-k-m"` → `('GPT-OSS-10.2b-q4-k-m', 8080)`
    - `"GPT-OSS-10.2B-Q4-K-M"` → `('GPT-OSS-10.2B-Q4-K-M', 8080)`
    - `"models/gpt-oss-10.2b-q4-k-m"` → `('models/gpt-oss-10.2b-q4-k-m', 8080)`
    - `"local:gpt-oss-10.2b-q4-k-m"` → `('local:gpt-oss-10.2b-q4-k-m', 8080)`
    - `"gpt-oss-10b-q4_k_m.gguf"`, `"gpt-oss-10.2b-q4-k-m-v2"`, `"gpt-oss-20b"` → acceptées.
    - (À noter : un `/` initial est bien rejeté par `LocalBackend` via `MODEL`, et les espaces de bord sont bien strippés.)
  - **Impact & correction minimale** : l'invariant P0.2 de refus du modèle retiré `gpt-oss` est trivialement contournable. Vérifier `lowered = chosen.lower()` contre `"gpt-oss" in lowered` (ou une liste de familles retirées normalisées en minuscules), et ajouter des cas négatifs casse/préfixe/variante dans `tests/test_p02_local_security.py`.

- **I2 — Dépendance active à `quant-local-model.service` et appels explicites `gpt-oss-10.2b-q4-k-m` résiduels dans `deploy/` (sous-évalués dans `RECEIPT-P0.2.md`)**
  - **Fichiers / lignes** :
    - `deploy/oracle_stage.sh:20-21, 46, 50, 83, 95`
    - `deploy/oracle_m01_repair.sh:104-105, 118, 128, 163, 177, 181, 198`
    - `deploy/oracle_m02_stage.sh:20-21, 52`
    - (Aussi `tools/oracle_decision_benchmark.py:16`, `tools/verify_oracle_m01.py:9` avec `MODEL="gpt-oss-10.2b-q4-k-m"`, et `deploy/hermes/oracle_acquire.sh:22` en lecture seule `systemctl show`.)
    - `RECEIPT-P0.2.md:29` minimise cela en parlant uniquement de « vérification de présence d’un `MODEL_PID` ».
  - **Contre-exemple concret** : exécuter l'un des trois scripts `deploy/oracle_*.sh` sur Oracle exige `systemctl is-active --quiet quant-local-model.service`, vérifie le poids `/opt/quant-research-local-model/.../gpt-oss-10b-q4_k_m.gguf` et lance `jarvis.pilot --local-model gpt-oss-10.2b-q4-k-m` (et `test_p02_deploy_scripts_never_reactivate_quant_simulated` ne contrôle que `assert_quant_units_inactive` sur les 4 unités `quant-research-worker*`).
  - **Impact & correction minimale** : bien que non exécutés et sans réactivation des timers Quant, ces scripts restent couplés à l'unité/modèle historiques. Retirer ou marquer explicitement ces 3 scripts comme retraités (`exit 2` comme `deploy/hermes/oracle_qwen_*.sh`), ou documenter honnêtement dans `RECEIPT-P0.2.md` qu'ils requièrent encore `quant-local-model.service` et `gpt-oss` et ne doivent plus être lancés.

- **I3 — Contournements réels de la garde AST `gpt-oss` dans `tools/check_governance.py`**
  - **Fichier / lignes** : `tools/check_governance.py:78-111`.
  - **Contre-exemples concrets** (vérifiés en mémoire contre la logique exacte) : la garde n'inspecte que `ast.Assign`, `ast.AnnAssign` et les valeurs par défaut de fonctions (`FunctionDef`/`AsyncFunctionDef`), et `_contains_retired_model` ne détecte qu'un `ast.Constant` contenant `"gpt-oss"`. Retournent `[]` (aucune erreur) :
    - `os.environ.get("JARVIS_MODEL", "gpt-oss-10.2b-q4-k-m")` (appel `ast.Call`)
    - `p.add_argument("--model", default="gpt-oss-10.2b-q4-k-m")` (appel `ast.Call`)
    - `LocalBackend("gpt-oss-10.2b-q4-k-m", 8080)` (argument direct)
    - `resolve_model_config({"m": "gpt-oss-10.2b-q4-k-m"})`
    - `def f(cfg={}): return cfg.get("model", "gpt-oss-10.2b-q4-k-m")`
    - `DEFAULT = "gpt-" + "oss-10.2b-q4-k-m"` et `DEFAULT = f"gpt-{'oss'}-10.2b-q4-k-m"` (concaténation / f-string découpée).
    - De plus, lignes 97-98 ignorent toute assignation à `RETIRED_MODELS` sans vérifier qu'elle est utilisée dans un refus (`if ... in RETIRED_MODELS`).
  - **Impact & correction minimale** : une réintroduction par `os.environ.get(..., "gpt-oss...")` ou `add_argument(default="gpt-oss...")` passe `check_governance.py`. Parcourir tous les nœuds `ast.Constant` / `ast.Call` hors assignation exacte `RETIRED_MODELS = frozenset({...})` (et évaluer les `ast.BinOp(Add)` simples entre chaînes constantes).

- **I4 — Angles morts de la garde systemd anti-Quant dans `tools/check_governance.py`**
  - **Fichier / lignes** : `tools/check_governance.py:50-53, 59-75, 232-244`.
  - **Contre-exemples concrets** (vérifiés en mémoire ; hors directives invalides comme la casse minuscule que systemd ignore) :
    - **Directives non couvertes** : `Also=quant-local-model.service`, `PartOf=quant-local-model.service`, `ExecStart=/usr/bin/systemctl start quant-local-model.service`, `ExecStartPre=/usr/bin/systemctl start quant-local-model.service` → retournent `[]`.
    - **Autres unités Quant** : `Requires=quant-research-worker-v2.timer` → retourne `[]` (seul `quant-local-model.service` est recherché).
    - **Fichiers non scannés** : seul `deploy/systemd/jarvis-oracle.service` est lu ; `deploy/systemd/jarvis-oracle.timer` et d'éventuels drop-ins `deploy/systemd/*.d/*.conf` ne sont pas contrôlés.
    - **Continuation avec commentaire** : `_unfold_systemd_lines` (ligne 65) : `Requires=foo.service \\\n# comment\n  quant-local-model.service` est cassé au niveau du `# comment` (vide `buf` et isole la ligne suivante sans `=`), retournant `[]`.
  - **Impact & correction minimale** : scanner tous les `*.service`, `*.timer` et `*.conf` sous `deploy/systemd/`, ignorer les lignes `#`/`;` même pendant une continuation, élargir aux directives `Also`/`PartOf`/`ExecStart*`/`JoinsNamespaceOf` et aux unités `quant-*` (hors commentaires).

- **I5 — Écart entre l'énoncé de restitution P0.3 (« reçu, citations ») et le HTML réellement livré à B**
  - **Fichiers / lignes** : `RECEIPT-P0.3.md:32`, `tests/test_p03_local_a_to_b_journey.py:444-445, 514, 517`, `dev/m05/lease-readback/documentary_advice_view.py:174, 185-192`, `dev/m05/lease-readback/render_lease_document_check.py:67-78`.
  - **Constat factuel** : le reçu P0.3 et le commentaire du test indiquent que le processus B « relit le résultat original, le reçu, les citations et l'avis M04+M02 ». En réalité, le HTML rendu côté B :
    - n'affiche **aucun** `task_id` / identifiant de demande originale (asserté absent ligne 444),
    - n'affiche **aucune** empreinte de reçu (assertée absente ligne 445),
    - n'affiche **aucune** coordonnée de citation (`E01..E04` / numéro de ligne), seulement le libellé générique `Justification 1` → `Un résultat positif est consigné pour git.source.`
    - et dans le test sous-processus, `expected_receipt` est injecté directement depuis le `stdout` du Worker dans `Grant` (ligne 517) plutôt que découvert via une interface de relecture autonome.
  - **Impact & correction minimale** : l'omission des IDs internes dans le HTML est un choix de conception documenté de PR `#131` (`documentary_advice_view.py:174`), donc ce n'est pas une faille de sécurité ; mais le libellé de `RECEIPT-P0.3.md:32` sur-revendique ce qui est visible côté B. Préciser explicitement dans le reçu que le reçu/citations exactes sont vérifiés côté serveur et non affichés en clair dans le HTML de B (et que `expected_receipt` est fourni au harnais `Grant`).

#### `MINEUR`

- **M1 — Scan des noms de secrets sensible à la casse et lacunes `.gitignore` (`tools/check_governance.py:219-229`, `.gitignore:6-18`)** : `.ENV`, `ID_RSA`, `.envrc`, `id_rsa.bak`, `id_ed25519_backup`, `server.pem.bak` retournent tous `ALLOWED` dans `check_governance.py` (seul `p.suffix.lower()` est normalisé en minuscules) et `.envrc` / `*.bak` ne sont pas couverts par `.gitignore`. (Les symlinks cassés nommés `.env` sont aussi ignorés par `p.is_file()`.) Correction : normaliser `name.lower()` et étendre si souhaité à `.envrc`, `*.bak`.
- **M2 — Comparaison tautologique dans `dev/m05/lease-readback/native_release.py:105`** : `or not _same_hex(grant.receipt_sha256, grant.receipt_sha256)` ne valide que le format 64-hex (la comparaison réelle avec le reçu lu se fait bien ligne 130).
- **M3 — Horloge non injectée de façon homogène (`dev/m05/lease-readback/native_release.py:135, 148, 206`)** : `_fresh()` utilise `self.wall()`, alors que la vérification d'expiration de `signed_read` utilise `time.time()` en dur.
- **M4 — Incohérence mineure dans `jarvis/core.py:837`** : `run_once()` reconnaît `{"STOP_EFFECT_OUTCOME_UNKNOWN", _D04_AMBIGUOUS}` mais omet `"EXPIRED_EFFECT_OUTCOME_UNKNOWN"`. Reste fail-closed (lève `STALE_OR_STOPPED_LEASE` au lieu de retourner `BLOCK`, et `submit()` n'accepte pas d'opérations hors `OPS`).
- **M5 — Couverture incomplète du test `SingleResultSurface` / `PrivateTrialWindow` (`tests/test_p03_local_a_to_b_journey.py:923-1019`)** : ne teste ni `/login`, `/auth/password-login`, `/auth/logout`, `websocket`, ni `window.matches_route()`, ni l'expiration d'horloge / mismatch de boot de `PrivateTrialWindow`, ni `window.close()` pendant l'exécution de `inner_app`.
- **M6 — Petits écarts documentaires / traçabilité des preuves** :
  - `RECEIPT-P0.1.md:18-21` rattache `ADDED=243, NEW_SKIPS=[], REMOVED_SKIPS=[]` à `controle-relais-p01-r2.log`, alors que `controle_relais.py` s'arrête dès les 2 tests disparus (rc=2) sans afficher ces chiffres (nos vérifications indépendantes confirment toutefois qu'ils sont **exacts**).
  - `RECEIPT-P0.3.md:30` (« 22/22 OK en 36,837 s ») et `RECEIPT-P0.4.md:21` (« rejoué isolément : ok en 1,736 s ») n'ont pas de fichier log dédié dans `/home/antigravity/jarvis-p01-proofs/` (couverts par `candidate-p03.log` et `candidate-p04-r2.log`).
  - `RECEIPT-P0.4.md:39` mentionne `jarvis-p01-p03-offline-23529b69.tar.gz`, absent du dossier `jarvis-p01-proofs/`.
  - `tools/check_governance.py:127-132` : `split("---", 2)` n'exige pas que `SKILL.md` commence par `---` (un préambule avant le frontmatter passe).
  - `ETAT.md` (10 lignes ajoutées en P0.4) ne mentionne pas le décompte final P0.4 (`713` / `701` OK) ni le SHA du commit P0.4 lui-même.

---

### 2. Points vérifiés propres

- **Empreintes et journaux** : tous les SHA-256 des artefacts P0.1–P0.4 (`p01-59367f6c-to-0239995c.patch`, `p02/p03/p04` deltas & cumulatifs, logs, summaries, manifests) correspondent exactement aux reçus. Décomptes recomputés indépendamment via `controle_relais.load()` :
  - `base-59367f6c-r2` : `452` (`440` OK, `12` skipped) → `candidate-0239995c-r2` : `693` (`681` OK, `12` skipped, exactement 2 renommages `test_T10_*` dans `tests/test_core.py`, `ADDED=243`, `NEW_SKIPS=[]`, `REMOVED_SKIPS=[]`).
  - `candidate-p02` : `703` (`691` OK, `12` skipped, `missing=0`, `added=10`).
  - `candidate-p03` : `708` (`696` OK, `12` skipped, `missing=0`, `added=5`).
  - `candidate-p04` : `rc=1`, timeout transitoire 20 s sur `test_pilot.PipelineTests.test_live_scheduler_discovers_new_git_commit_and_stop` confirmé au traceback. `candidate-p04-r2` : `713` (`701` OK, `12` skipped, `missing=0`, `added=5`).
  - Tous les blob SHAs listés dans `RECEIPT-P0.3.md` et `RECEIPT-P0.4.md` (`.gitignore`) correspondent au `HEAD` `784b46d3`. Arbre de travail propre.
- **`jarvis/core.py` (anti-double-effet & quarantaine)** : `LOCAL_READONLY_IDEMPOTENT_OPS = frozenset({"sha256", "line_count"})` ; `submit()` refuse tout `op` hors `OPS` ; toute opération non idempotente/inconnue expirée passe en `BLOCK` (`EXPIRED_EFFECT_OUTCOME_UNKNOWN`, `generation+1`) ; `stop()` et `_quarantine_legacy_stop_locked()` bloquent durablement (`STOP_EFFECT_OUTCOME_UNKNOWN`) sans réactivation via `unpark()`, `submit()`, `renew()` ou `finish()` ; `authorized_document_read` est isolé des workers génériques et `withdraw()` gère `PENDING`/`LEASED`/`DONE_VERIFIED` proprement.
- **`deploy/systemd/jarvis-oracle.service` & `deploy/hermes/oracle_qwen_*.sh`** : zéro référence Quant active dans `jarvis-oracle.service` et `jarvis-oracle.timer` ; `oracle_qwen_gate.sh` et `oracle_qwen_repair.sh` sont réduits à des stubs `exit 2` (`BLOCK_LEGACY_M02_QUANT_COUPLED_RUNNER`).
- **`dev/m02/closed_evidence_gate.py` & `dev/m02/l06_tool_judgment.py`** : le correctif 2 lignes retire bien `IDENTITE_CONTRADICTOIRE` de `allowed` ; `closed_evidence_gate.resolve()` / `review()` ferment correctement les faits périmés `CALQUE` (filtre `(scope, revision)`), la fermeture transitive `(execution, observation_pin)`, les conflits d'identité d'observation, les clés JSON dupliquées et la séparation `PLAN`/`LIVRAISON`.
- **`NativeRelease` & substitution** : la substitution de checkpoint, de `receipt_sha256`, de `read_wire` ou de destinataire à compteurs égaux `[7,19,3,3,3]` est bien neutralisée (`avis indisponible` / `UNAVAILABLE`), la neutralisation post-`STOP -> RESUME` (`completion > epoch`) et la dégradation entre `prepare()` et `handoff()` sont propres.
- **`.gitignore` et `ETAT.md`** : les 13 motifs requis sont présents (`.env`, `.env.*`, `!.env.example`, clés/certificats courants) et le diff `ETAT.md` est strictement append-only (+10 lignes).

---

### 3. Verdict

**`CORRECTIONS_REQUISES`** — Le socle `jarvis/core.py`, l'anti-substitution `NativeRelease` et `closed_evidence_gate.py` tiennent solidement l'audit, mais les contournements triviaux de `RETIRED_MODELS` (`jarvis/oracle_wake.py`), des gardes AST/systemd (`tools/check_governance.py`) et les dépendances résiduelles `quant-local-model.service`/`gpt-oss` dans `deploy/oracle_*.sh` invalident une partie des garanties P0.2/P0.4 revendiquées en `VERT DEV`. Il faut un court lot correctif ciblé (I1–I4) et un ajustement de précision du reçu P0.3 (I5) avant validation DEV définitive.
