# M02 — candidat TI06 v2 : garde de forme fail-closed

Date : 16 décembre 2026  
Statut : PASS_SCOPE_TI06_FAIL_CLOSED_RUN_SHAPE_CANDIDATE / PARK_ADOPTION_PENDING_DISTINCT_REVIEW

## Base et périmètre

- Base : candidat TI06 single-mechanism, commit `2254ae63e6e04b4ccd680af2bfdc7b525932c390`, prédicat blob `de94a8383aa10b004d9c5cb83ece31eed2e4124c`.
- Finding source-derived : branche `m02/ti06-malformed-run-shape-challenge-20261216`, dernier commit `f1c879a52851355d7ffed25e244be7df6d1b5952`.
- Nouvelle branche de candidat séparée ; aucun changement à la branche source, au candidat précédent ou au code produit.

## Correction minimale proposée

- Refuser un run non-dict avant tout `.get()` avec `UNKNOWN_RUN_SHAPE`.
- Refuser une paire dont `baseline` ou `candidate` n'est pas un dict avant d'appeler `check_run`.
- Conserver les gardes cache/mémoire single-mechanism et les contrôles d'identité existants.
- Ne pas transformer le verdict de complétude en revendication de performance.

## Vérification réellement exécutée

Environnement : CPython 3.13.5, Linux-6.18.64-x86_64-with-glibc2.41.  
Exécution : script compilé puis exécuté dans le noyau Python isolé de cette session via `exec(compile(...))`.  
Script SHA-256 : `d343e24dd4b62fd227601d2fea66ce1aa8cfc3e224b90f3e8658d93cbb143a83`.  
Journal SHA-256 : `f48d2142785d77b29214c75b793cf362900a4edd5472e90583200bb39838e95b`.  
Résultat : 14/14 cas ; contrôles cache/mémoire nominaux et refus du mélange préservés ; null/listes/paire malformée retournent UNKNOWN ; paire nominale reste PASS de complétude sans revendication de performance.

## Limites

Fragment de garde source-derived, non intégré au `check_pair` complet ni à un package ; aucune suite complète ou backend réel exécuté. Le reçu n'établit pas le contexte réellement servi, l'existence/fraîcheur du cache ou de la mémoire, la qualité du modèle ou un gain de performance. Revue distincte encore due avant adoption.

Aucun modèle, Hermes, Qwen, runtime, endpoint, réseau, Oracle, Quant, projet réel, permission, service, seuil, coût, activation, corpus final ou holdout utilisé ou modifié. C2 reste `STOP / NON_EXECUTED`. Aucun APPROVE formel n'est revendiqué.
