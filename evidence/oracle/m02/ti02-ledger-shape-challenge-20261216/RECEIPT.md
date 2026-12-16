# M02 — contre-épreuve TI02 : types du juge qualité et du plafond de coût

Date : 16 décembre 2026  
Statut : PASS_SCOPE_TI02_LEDGER_SHAPE_CHALLENGE / FINDING_TI02_ORACLE_KIND_UNHASHABLE_TYPEERROR / FINDING_TI02_BOOLEAN_COST_BUDGET_ACCEPTED / PARK_VALIDATOR_PATCH_PENDING_REVIEW

## Sujet et sources épinglées

- Branche evidence-only : `m02/ti02-ledger-shape-challenge-20261216`.
- Base : `main` @ `fb68907c5fe2e55491812677236d8eb3699be578`.
- Contrat TI02 : branche `m02/ti02-full-cost-ledger-contract-20261216`, HEAD `e9fa950ed6deedc376162b08376468345c5f4ff1`, `challenge.py` blob `5747a1a26a902e3fed55b94579002261f622943b`, reçu blob `5da0b6304351ca081850d92a6360724a1e46b5fd`.
- Aucun challenge négatif ou correctif concurrent TI02 n'était présent dans les branches vérifiées.

## Test prévu et exécution réelle

Commandes :
`python3 -I -m py_compile /mnt/data/ti02-ledger-shape-challenge.py`  
`python3 -I /mnt/data/ti02-ledger-shape-challenge.py`

Environnement : CPython 3.13.5 ; Linux 6.18.64 x86_64 GNU/Linux.

- `challenge.py` : SHA-256 `cca2ecb8fb0976a82487741a8db0bc8ab136e689f753cd289f99a692e529315d`, blob Git `77a34b1a1f45f0cace8b423603375b5a6d66b41b`.
- `run.log` : SHA-256 `1726f95ea206e168f90c597c9d6804de00bd8498e7f5565ac9529e87d50d00a7`, blob Git `182a92ae516a872b9042cdc14a0ce201c05e6678`.
- Exécution isolée : exit 0 ; `py_compile` PASS ; 5/5 dispositions attendues ; contrôle qualité nominal PASS ; coût numérique zéro PASS.

**Limite de méthode :** reproducer des deux prédicats exacts de `check_run()` (classification du juge et comparaison du budget de coût), pas exécution byte-identique de la suite complète TI02. Les contrôles sont synthétiques ; aucun modèle, runtime, backend ou coût réel n'est exercé.

## Findings

1. **Type non hashable du juge qualité.** Le prédicat source vérifie `q.get("oracle_kind") not in {...}` sans vérifier au préalable que la valeur est une chaîne. Une liste JSON telle que `["deterministic_test"]` lève `TypeError` au lieu de retourner `UNKNOWN_INDEPENDENT_QUALITY_ORACLE`. Le garde scratch vérifie le type avant l'appartenance à l'ensemble.
2. **Booléen accepté comme budget de coût nul.** Le prédicat source vérifie seulement `budget.get("external_cost_eur") != 0.0`. En Python, `False == 0.0` ; un plafond JSON `false` est donc accepté comme un budget de coût zéro et le ledger peut retourner `PASS_LEDGER_COMPLETE`. Le garde scratch exige un nombre exact (int/float, pas bool), fini et égal à zéro ; sinon `UNKNOWN_BUDGET_CAP`.

Le contrôle nominal avec `0.0` reste PASS. L'absence du champ coût est UNKNOWN dans le garde scratch ; le prédicat source la classe BLOCK_NONZERO_EXTERNAL_COST, sans faux PASS.

## Décision et limites

- `PASS_SCOPE_TI02_LEDGER_SHAPE_CHALLENGE`.
- `FINDING_TI02_ORACLE_KIND_UNHASHABLE_TYPEERROR`.
- `FINDING_TI02_BOOLEAN_COST_BUDGET_ACCEPTED`.
- `PARK_VALIDATOR_PATCH_PENDING_REVIEW` : correctif de référence scratch uniquement ; aucun patch appliqué à la branche TI02 source.
- Aucun ledger de coût réel, modèle, runtime, backend, appel réseau, corpus final, qualification ou performance n'est revendiqué.
- C2 demeure **STOP / NON_EXECUTED**.
- Aucun code produit, modèle, Hermes, Qwen, endpoint, réseau, corpus final/holdout, Oracle, Quant, projet réel, permission, service, seuil, coût réel, activation ou merge touché.
- Aucun `ETAT.md` modifié dans ce commit evidence-only ; consolidation réservée au coordinateur.

