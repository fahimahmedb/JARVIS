# M02 — contre-épreuve du budget apparié TI06

Date : 2026-12-16  
Statut : `PASS_SCOPE_TI06_BUDGET_BOUNDARY_CHALLENGE` / `FINDING_TI06_EQUAL_BUDGET_NOT_ENFORCED_BY_PAIR_GATE` / `PARK_TI06_COMPARABILITY_PENDING_BUDGET_BINDING`

## Sujet exact et sources

- Canon de départ : `main` `a37961169fb697f164a7636dd8fc6c55bb8ce5f6`.
- Contrat TI06 : `docs/oracle/m02/02_BESOINS.md`, blob `2fc4a35ce451dc95433289043df7932acb2cdc74`, ligne 16 : comparaison des mécanismes à budget égal et frontière à calcul accru explicitement admis.
- Stratégie : `docs/oracle/m02/04_STRATEGIE_TESTS.md`, blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`, ligne 13 : même corpus, comparaison contexte/cache/mémoire à budget égal puis budgets croissants explicitement admis.
- Candidat v2 relu : branche `m02/ti06-malformed-run-shape-candidate-v2-20261216`, HEAD `44ee964f297e937e8518c4e155d5e3d04725d911`; `shape_guard_v2.py`, blob `50b7118abd7e79166bd5be1214a9332f1dddf66f`.
- Les lignes 37–61 de ce candidat exigent les identités non vides et vérifient mécanisme, condition et `case_id`, mais ne définissent, n'exigent ni ne comparent un champ de budget.

## Test réellement exécuté

Environnement : CPython 3.13.5, scratch local, `python3 -I`, exit 0. Le témoin recopie les fonctions exactes `check_mechanism`, `check_run` et `check_pair` du blob candidat ; ce n'est pas l'import du package complet ni l'exécution du backend.

- Contrôle positif : paire avec budget égal → `PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM`.
- Contre-exemple 1 : paire sans aucun champ de budget → même PASS.
- Contre-exemple 2 : même `case_id`, même modèle et runtime, mais budget baseline = 1 et candidat = 1000 → même PASS.
- Les identités modèle/runtime et le cas ont été maintenus égaux dans le contre-exemple afin d'isoler le défaut de budget.

Script : blob Git attendu `1bb4b45c9149a172313e26a9b987e0ad56715ffd`, SHA-256 `992feb30937e6c0060d6d2d72fde4a14f4c72480015aec1d322b43cc10c7f7b1`.  
Journal : blob Git attendu `ab40daeb6863eb5fb99e29aa6531a770c59d2c90`, SHA-256 `a7d1ec7e06d80dd420689f83a2cd100e31c9ce578e29486b1bfd338d60df88bb`.

## Conclusion et limites

**Finding borné :** le candidat peut déclarer une paire `PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM` sans preuve de budget et même avec des budgets différents. Il ne garantit donc pas, à lui seul, la comparabilité TI06 à budget égal. Ce test ne démontre pas de faux gain ni de revendication de performance : le statut précise explicitement `NO_PERFORMANCE_CLAIM`. Il démontre une lacune d'intégrité du contrat de paire.

**Correction minimale à décider par le propriétaire du candidat :** exiger une identité/vectorisation de budget pré-enregistrée sur les deux runs et comparer les valeurs exactes pour la phase à budget égal ; traiter l'absence ou le mismatch comme `UNKNOWN`. Les comparaisons à budgets croissants doivent rester des strates distinctes et explicitement admises. Aucun nom de champ, unité ou seuil nouveau n'est imposé ici.

Le candidat v2 reste un fragment de garde de forme ; son 14/14 ne qualifie ni l'expérience TI06 complète, ni le backend, ni les budgets réels, ni la qualité du modèle. La correction de forme peut être évaluée séparément, mais la comparabilité TI06 demeure PARK jusqu'à liaison explicite du budget. Aucun patch appliqué.

Aucun modèle, Hermes, Qwen, runtime, backend, endpoint, réseau, corpus final/holdout, évaluateur humain réel, Oracle, Quant, projet réel, permission, service, seuil, coût, activation, merge ou STOP modifié. C2 reste `STOP / NON_EXECUTED`.
