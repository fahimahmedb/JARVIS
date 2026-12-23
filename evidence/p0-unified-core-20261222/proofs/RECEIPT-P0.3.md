# Reçu P0.3 — Parcours local isolé A → Worker autonome → B

- **Statut** : `VERT DEV` (DEV local isolé uniquement, sans réseau externe, sans Oracle, sans iPhone, sans Hermès natif, sans publication)
- **Base `main`** : `59367f6c6a3cadddf992d74905106cf8aca771a3`
- **Parent P0.2** : `1f229abd4afa288120a1293cc0056b80f29b1112`
- **Commit local P0.3** : `23529b69144667688f476a631cb977527bd29966` (branche `integration/p0-unified-core` dans `/home/antigravity/jarvis-p01-workcopy`, non publié)
- **Guide appliqué** : `fahimahmedb/JARVIS-recette` @ `d6e2650cc6c547608e9bb3287ac80367c157327d` (`docs/RELAIS-JARVIS.md`, `docs/controle_relais.py`)
- **Revue indépendante** : absente (même fil)

## Sources intégrées (épinglées, vérifiées blob-SHA)

| Fichier | Source | Blob SHA | Taille | Notes |
| --- | --- | --- | --- | --- |
| `dev/m05/mobile_readback_response.py` | PR `#131` (`3ded7d22a0`) | `fc3a80885828` | 6 149 B | `SAFE_HEADERS` importé par `native_release.py` |
| `dev/m05/lease-readback/render_lease_document_check.py` | PR `#131` (`3ded7d22a0`) | `8ff935533b81` | 5 866 B | Rendu strict compteurs & neutre |
| `dev/m05/lease-readback/documentary_advice_view.py` | PR `#131` (`3ded7d22a0`) | `454c55f46cdc` | 10 065 B | Projection M04 + confirmation déterministe M02 |
| `dev/m05/lease-readback/native_release.py` | PR `#131` (`3ded7d22a0`) | `7391cf7524bc` | 11 025 B | `NativeRelease`, `Grant`, `Prepared`, `AlreadyHandedOff`, `UNAVAILABLE` |
| `dev/m05/lease-readback/private_trial_window.py` | PR `#131` (`3ded7d22a0`) | `c2f3869487e8` | 3 759 B | Fenêtre bornée `PrivateTrialWindow` |
| `dev/m05/lease-readback/single_result_surface.py` | PR `#131` (`3ded7d22a0`) | `5df068ff0e75` | 3 059 B | Surface ASGI résultat unique `SingleResultSurface` |
| `dev/m02/l06_tool_judgment.py` | PR `#138` (`1b10d69703`) | `1150e19e274e` | 9 714 B | Correctif 2 lignes : retire `IDENTITE_CONTRADICTOIRE` de `allowed` |
| `dev/m02/closed_evidence_gate.py` | PR `#138` (`1b10d69703`) | `1bead9c55b43` | 8 101 B | `resolve()` / `review()` sur faits fermés `(scope, revision)` |
| `tests/test_p03_local_a_to_b_journey.py` | P0.3 | local | — | 5 tests de bout en bout locaux |

Confirmations d'identité sans modification :
- `dev/m02/authorized_closed_advice.py` identique à `#138` (`1b10d69703`, blob `4f5d18922114`)
- `jarvis/dashboard.py` identique à `#131` (`3ded7d22a0`, blob `2276d25f294c`)

## Vérifications exécutées

1. **Suite ciblée M02/M03/P0.1/P0.2** : 22/22 `OK` en 36,837 s (`rc=0`).
2. **Suite P0.3 (`tests/test_p03_local_a_to_b_journey.py`)** : 5/5 `OK` en 10,234 s (`rc=0`) :
   - `test_p03_a_submit_close_autonomous_worker_once_b_readback_with_m02_rule` : 3 sous-processus Python `-I -B` séparés (A dépose `PENDING` puis ferme → Worker détaché exécute 1 seule fois `DONE_VERIFIED`, `attempts=1`, `LEASED=1`, 2e cycle `NONE` → dépôt source jetable supprimé → B relit via `NativeRelease` + `advice_for_current` + `direct_judgment` et obtient `[7,19,3,3,3]`, `Avis documentaire M04, confirmé par la règle M02 sans modèle`, `wire_calls=0`, `tool_calls=0`, `new_execution_authority=False`, SQLite strictement inchangé octet pour octet).
   - `test_p03_rejects_substitution_between_equal_counter_requests` : Alpha (contradiction) et Bêta (copie) à compteurs égaux `[7,19,3,3,3]` sur la même base SQLite ; échange de checkpoint → `avis indisponible`, échange `receipt_sha256` / `read_wire` / destinataire → `UNAVAILABLE`.
   - `test_p03_rejects_stale_calque_decoy_fact_and_conflicting_identity` : fait périmé `CALQUE` `F4` (ancienne révision) + leurres `PLAN`/`LIVRAISON` → `ABSTENTION` (`NO_SUFFICIENT_IN_SCOPE_PASS`) et `MODEL_PROPOSAL_BLOCKED` (`validated_suggestion=None`, `authority_granted=False`) ; conflit d'identité d'observation → `CONFLICT_WITHIN_SAME_OBSERVATION_IDENTITY` / `ABSTENTION` et `direct_judgment` → `RULE_NOT_DETERMINATE` ; fausse portée `synthetic_reviewed_evidence` dans `decision_rule` → pas de label M02.
   - `test_p03_rejects_withdrawal_expiry_stop_and_revocation_preserving_history` : expiration reçu / enveloppe `signed_read` / fenêtre `Prepared`, révocation entre `prepare` et `handoff` (`UNAVAILABLE` + `AlreadyHandedOff`), retrait signé Alpha (avis indisponible sur Alpha, Bêta intact, reçus historiques préservés octet pour octet), `STOP` avant/pendant `handoff` (`UNAVAILABLE`) et après `STOP -> RESUME` (ancien avis neutralisé, 0 réexécution, `attempts=1`).
   - `test_p03_single_result_surface_and_private_trial_window_local_asgi` : ASGI en mémoire (zéro socket), `GET /jarvis-lecture-test` → `200` avec en-têtes `Cache-Control: private, no-store, max-age=0`, `Referrer-Policy: no-referrer`, `X-Content-Type-Options: nosniff`, `CSP frame-ancestors 'none'` et avis M04+M02 ; mauvais chemin / `POST` / query / fenêtre fermée → `404` corps vide.
3. **Suite complète isolée et séquentielle (`candidate-p03.log`)** : `708` tests exécutés (`696` `OK`, `0` `FAIL`, `0` `ERROR`, `12` `SKIPPED` Hermès natifs habituels, `90/90` fichiers découverts, `bad_origins={}`, `rc=0`, 475,742 s).
4. **`controle_relais.py` (`candidate-p02.log` → `candidate-p03.log`)** : `COMPARAISON_OK base=703 candidat=708 réussis=696 ignorés=12 ajoutés=5 disparus=0 nouveaux_ignorés=0` (`rc=0`).
5. **`tools/check_governance.py`** : `PASS governance: 9 roles, 10 skills, 13 lot IDs, 3 evidence SHA256, relative links` (`rc=0`).

## Preuves locales et empreintes SHA-256

- `/home/antigravity/jarvis-p01-proofs/p03-delta.patch` : `e18a7e1a2a0d03fe4786043cf429e1a428d02bf11f4eecf109e9628344be5d6b`
- `/home/antigravity/jarvis-p01-proofs/p03-cumulative.patch` : `f34ac6592d31536370954508523445e68ad2b80ce95505ced6b0c67e365f38d5`
- `/home/antigravity/jarvis-p01-proofs/candidate-p03.log` : `bda84b0e5f841854fa9428cdcc41e587e064f5e70f79f8a5c9dcba96e8d19887`
- `/home/antigravity/jarvis-p01-proofs/candidate-p03.summary.json` : `340c332bac2e43cf000775d145bc92c0f0b5743c306e84bedac74d6978429580`
- `/home/antigravity/jarvis-p01-proofs/controle-relais-p03.log` : `66613ac664b14d977f7e36c4194f59bc101376be13a9f4bae842821185e22a6d`
- `/home/antigravity/jarvis-p01-proofs/p03-governance.log` : `f058513736f542a0815256272e0d269d3f5b4a126d595c978069840b4cf0cd79`
- `/home/antigravity/jarvis-p01-proofs/manifest-p03.json` : `96da029b72c1d0b2a85b7835f51a5bfd14254540fe0e8862b233f372e3cece3f`

## Limites et risques restants

- Validation strictement locale sur fixtures synthétiques (ni Hermès natif, ni modèle Qwen, ni Oracle, ni tunnel privé, ni iPhone réel).
- La copie `/home/antigravity/jarvis-p01-workcopy` est locale et non publiée (persistance hors session non garantie tant qu'elle n'est pas publiée).
- `dev/m05/lease-readback/` porte un tiret et reste chargé via `runpy`/`sys.path` comme dans PR `#131`.
- `OUTCOME_UNKNOWN_NO_RESUBMIT` maintenu sur J1 (`JARVIS-recette` jobs `157208670063` / `157224220916`).
- Revue indépendante absente (même fil).
