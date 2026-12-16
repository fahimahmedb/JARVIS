# M02 — contre-épreuve TI06 : unicité de l'identité des deux runs

Date : 16 décembre 2026  
Statut : PASS_SCOPE_TI06_RUN_ID_CHALLENGE / FINDING_TI06_RUN_ID_DISTINCTNESS_NOT_ENFORCED / PARK_CONTRACT_SEMANTICS_REVIEW

## Sujet et sources épinglées

- Branche evidence-only : `m02/ti06-run-id-distinctness-challenge-20261216`.
- Base : `main` @ `eff2cf4c40ff88b32f75545bfcef0627fe662935`.
- Contrat TI06 : branche `m02/ti06-context-cache-memory-evidence-contract-20261216`, HEAD `8974c53e76245f7ddee287c9dbf49cb68de9e79d`, `challenge.py` blob `d6d6b04428c594b593fa32596186c685f57ad604`, reçu blob `470b67a2dd9d62fcaf6f3e0521dfbbbbced5569f`.
- Challenge négatif existant : branche `m02/ti06-ti07-gate-negative-challenge-20261216`, HEAD `047a0866bf0aa4a03545375329f6494073f478f8`, reçu blob `3ae921cddd41450c68892fed909c9fad925a39bf`.
- Candidat de correction single-mechanism déjà existant : branche `m02/ti06-context-cache-memory-evidence-contract-fix-20261216`, HEAD `2254ae63e6e04b4ccd680af2bfdc7b525932c390`, script `corrected_predicates.py` blob `de94a8383aa10b004d9c5cb83ece31eed2e4124c`. Cette correction ne modifie que l'exclusivité cache/mémoire ; elle n'est pas modifiée ici.

## Test prévu et exécution réelle

Commandes :
`python3 -I -m py_compile /mnt/data/ti06-run-id-distinctness-challenge.py`  
`python3 -I /mnt/data/ti06-run-id-distinctness-challenge.py`

Environnement : CPython 3.13.5 ; Linux 6.18.64 x86_64 GNU/Linux.

- `challenge.py` : SHA-256 `e2dbc6e629aa3dc4981faf160e1ce701fb9fe6289be94130842e0ed3077ada94`, blob Git `50b3e34a90d46c39450886b77736676ab6a841f5`.
- `run.log` : SHA-256 `9460a71663c04899c5c388641ebaa352645eaabc5162a10f3bb2aa9f8fae6679`, blob Git `208d8c9e53d781f0eee75c00876890088c48a2df`.
- Exécution isolée : exit 0 ; `py_compile` PASS ; 1/1 contre-exemple reproduit ; témoin nominal PASS ; identifiant vide demeure UNKNOWN ; garde scratch rejette l'identité dupliquée.

**Limite de méthode :** reproducer autonome contenant les prédicats `run()`, `check_run()` et `check_pair()` copiés depuis le blob source TI06, et non exécution byte-identique de la suite complète. Aucun backend, cache/mémoire réel, modèle, runtime, endpoint, réseau ou mesure de performance n'est exercé.

## Finding et interprétation

Le témoin baseline/candidate conserve les conditions attendues, la même mission, les mêmes identités, le même budget et des mécanismes distincts. Seul `candidate.run_id` est remplacé par `baseline.run_id`.

- Garde actuel : `PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM`.
- Garde scratch avec contrôle de distinctness : `UNKNOWN_DUPLICATE_RUN_ID`.
- Contrôle positif : deux identifiants distincts restent acceptés.
- Contrôle négatif adjacent : identifiant vide reste `UNKNOWN_UNPINNED_IDENTITY`.

**Déduction à confirmer :** un champ nommé `run_id` est normalement l'identité d'une exécution ; deux bras baseline/candidate ne devraient donc pas partager le même identifiant. Le contrat TI06 et la stratégie consultés exigent une comparaison appariée et la conservation des identités, mais ne formulent pas explicitement une règle d'unicité de `run_id`. Il s'agit donc d'un gap de sémantique du contrat à clarifier, pas d'une preuve de défaut du backend ou du runtime.

Correction scratch proposée : après validation de chaque run, refuser `baseline.run_id == candidate.run_id` avec `UNKNOWN_DUPLICATE_RUN_ID`. Aucune correction n'est appliquée à la branche TI06 originale ou au candidat single-mechanism.

## Décision et limites

- `PASS_SCOPE_TI06_RUN_ID_CHALLENGE`.
- `FINDING_TI06_RUN_ID_DISTINCTNESS_NOT_ENFORCED`.
- `PARK_CONTRACT_SEMANTICS_REVIEW` : confirmer que `run_id` désigne une exécution unique avant adoption.
- Aucun gain de performance, cache/mémoire réel, modèle ou qualification n'est revendiqué.
- C2 demeure **STOP / NON_EXECUTED**.
- Aucun code produit, modèle, runtime, endpoint, réseau, corpus final/holdout, Oracle, Quant, projet réel, permission, service, seuil, coût, activation, merge ou branche source/fix existante modifié.
- Aucun `ETAT.md` modifié dans ce commit evidence-only ; consolidation réservée au coordinateur.

