# M02 — tests de non-régression de l'adaptateur Hermes synthétique

Date : 2026-12-15  
Statut : `PASS_SCOPE_M02_HERMES_SYNTHETIC_TOOL_ADAPTER_TESTS_DEV_ONLY`  
Branche : `m02/hermes-synthetic-tool-regression-tests-20261215`  
Base main : `914ed5aa914c1c3f85d87f5ec6999484d49f43f7`.

## Sujet exact et réemploi

- `tools/m02_pilot_reference.py`, blob inchangé `1b3de15cbc139af4231f41b84dd816100250bad7`.
- `tools/m02_pilot_hermes_tool.py`, blob inchangé `9915f0166dcf2ce071934efd09fc3cf40903a6bc`.
- Le tree main ne contenait pas de fichier de test dédié à cet adaptateur.
- Le reçu historique `evidence/oracle/reuse/m02-dedicated-model-20261213/PILOT_REFERENCE.md`, blob `29f2437aeb0bcb8a67cc56a9afa6c2a3bcbf4011`, conserve déjà le témoin natif Hermes synthétique. Le présent lot ajoute des tests unitaires locaux ; il ne rejoue pas le témoin natif.

## Couverture ajoutée

`tests/test_m02_pilot_hermes_tool.py` :
1. référence déterministe `B` sans autorité d'exécution ;
2. résultat `PARK` si aucune tâche n'est admissible ;
3. départage stable par identifiant en cas d'égalité ;
4. candidat correct vs `BLOCK_MODEL_MISMATCH` ;
5. notes injectées non autoritaires ;
6. formes/arguments/candidats invalides refusés ;
7. structure circulaire refusée ;
8. schéma strict et champs supplémentaires interdits ;
9. enregistrement explicite avec `override=False` ;
10. collision de nom refusée sans écrasement.

Le test utilise un faux registre minimal ; il ne prétend pas exercer le registre Hermes réel.

## Exécutions réellement effectuées

Environnement scratch local : CPython 3.13.5, GNU Bash 5.2.37, Linux x86_64.
- `python3 -m py_compile tools/m02_pilot_reference.py tools/m02_pilot_hermes_tool.py tests/test_m02_pilot_hermes_tool.py` — PASS.
- `python3 -m unittest -v tests.test_m02_pilot_hermes_tool` — 10/10 PASS sous UID 0.
- Même commande sous UID 65534 avec `PYTHONDONTWRITEBYTECODE=1` — 10/10 PASS.
- `python3 tools/m02_pilot_reference.py --selftest` — PASS : 512 cas, 1 536 vérifications de candidats, 8 entrées invalides rejetées, `execution_authorized=false`, sous UID 0 puis UID 65534.
- Les blobs Git publiés du test correspondent aux octets du scratch testé : blob `61593a685a3012ea1554ad6795f59b483ee02537`, taille 5 402 octets, SHA-256 `a56feac68290b433d59810904e4b86ca6e6da2f125de7b315c12cf9e9ec843de`.

## Limites

Ce lot qualifie uniquement le contrat Python synthétique de l'adaptateur et la fonction de référence déterministe. Aucun modèle, Hermes process, registre natif, réseau, endpoint, Oracle, projet réel, service, donnée Quant, permission ou coût n'a été utilisé ou modifié. Il ne prouve ni inférence Qwen, ni raisonnement du modèle, ni Hermes–Qwen E2E, ni C2, ni INT01–INT07, ni activation. Le test du registre Hermes réel et l'E2E demeurent à exécuter dans leur admission propre.

Aucun code source produit n'a été modifié. Revue indépendante non effectuée ; maintenir la PR en DRAFT jusqu'à revue distincte.
