# M02 — contre-épreuve TI06 : forme des runs malformés

Date : 16 décembre 2026  
Statut : PASS_SCOPE_TI06_MALFORMED_RUN_SHAPE_CHALLENGE / FINDING_UNSTRUCTURED_EXCEPTION_ON_RUN_SHAPE / PARK_FAIL_CLOSED_GUARD_PATCH_PENDING

## Sujet exact et sources

- Source TI06 : branche `m02/ti06-context-cache-memory-evidence-contract-20261216`, HEAD `8974c53e76245f7ddee287c9dbf49cb68de9e79d`, `challenge.py` blob `d6d6b04428c594b593fa32596186c685f57ad604`.
- Candidat correctif : branche `m02/ti06-context-cache-memory-evidence-contract-fix-20261216`, HEAD `2254ae63e6e04b4ccd680af2bfdc7b525932c390`, `corrected_predicates.py` blob `de94a8383aa10b004d9c5cb83ece31eed2e4124c`.
- Contrat : `docs/oracle/m02/02_BESOINS.md`, blob `2fc4a35ce451dc95433289043df7932acb2cdc74`; `docs/oracle/m02/04_STRATEGIE_TESTS.md`, blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`.
- Lot evidence-only distinct ; aucune branche source/correctif ni code produit modifié.

## Méthode et exécution

Reproducer source-derived limité au chemin `check_pair → check_run → mécanisme`, et à la garde `check_mechanism` exacte du candidat. Ce n'est pas une exécution byte-identique de la suite complète.

Environnement : CPython 3.13.5, Linux-6.18.64-x86_64-with-glibc2.41.  
Exécution : script compilé puis exécuté dans le noyau Python isolé de cette session via `exec(compile(...))`.  
Script SHA-256 : `c8ae97394ab088efd1f246926557259abfc08dbcf20fe9af59bedc012e58406c`.  
Journal SHA-256 : `dd080dea646dc0616d7268d17103add7b78ce157f514f5558f209eee58b6501c`.  
Résultat : 9 cas ; témoins cache/mémoire et refus du mélange préservés ; trois entrées malformées produisent une exception ; le wrapper proposé retourne UNKNOWN.

## Findings

1. **Garde candidate appelée avec un run non-dict :** `candidate_check_mechanism(None)` lève `AttributeError` sur `.get()` au lieu de retourner un verdict `UNKNOWN`.
2. **Paire avec baseline nulle :** `check_pair` valide la forme externe du dictionnaire, puis transmet `baseline=None` à `check_run`; le premier `.get()` lève `AttributeError`.
3. **Paire avec candidat liste :** même exception pour un candidat `[]`. Le gate ne produit donc pas de résultat structuré pour ces paquets JSON malformés. Aucun faux PASS n'a été observé ; le finding concerne l'absence de réponse fail-closed structurée.

## Correction minimale proposée et limites

Valider `isinstance(run, dict)` avant tout `.get()` dans la garde et dans `check_run`; dans `check_pair`, vérifier que `baseline` et `candidate` sont chacun des dictionnaires avant de les parcourir. Retourner `UNKNOWN_RUN_SHAPE` au lieu de laisser remonter l'exception.

Le wrapper local de cette revue préserve les témoins cache/mémoire et retourne UNKNOWN pour les entrées nulles/listes. Il n'est pas appliqué au candidat ni au produit.

## Décision

`PARK_FAIL_CLOSED_GUARD_PATCH_PENDING`. Le candidat 9/9 sur ses cas déclarés conserve sa portée : isolation cache/mémoire. La robustesse des formes de paquet n'était pas couverte. Aucun modèle, Hermes, Qwen, backend, cache/mémoire réel, performance, corpus final, holdout, runtime, endpoint, réseau, Oracle, Quant, projet réel, permission, service, seuil, coût ou activation n'a été utilisé ou modifié. C2 reste `STOP / NON_EXECUTED`.
