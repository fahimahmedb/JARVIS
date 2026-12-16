# Transverse — challenge technique ciblé des tests adaptateur Hermes synthétique M02

Date : 2026-12-16  
Verdict : `NO_CHANGE_REQUIRED_FOR_CURRENT_TEST_DIFF` / `PARK_SCHEMA_BOUND_ASSERTION_COMPLETENESS` / `UNKNOWN_NATIVE_REGISTRY_SEMANTICS`

## Sujet exact et identité

- PR98 : https://github.com/fahimahmedb/JARVIS/pull/98 — OPEN / DRAFT.
- Branche M02 : `m02/hermes-synthetic-tool-regression-tests-20261215`.
- HEAD PR : `2744335c606b4fc215f32ecb081bf0d2f8f60505`; base : `8e116f53d2c149acfb7e384b2e7a4f5afac99a83`.
- Test ajouté : `tests/test_m02_pilot_hermes_tool.py`, blob `61593a685a3012ea1554ad6795f59b483ee02537`.
- Reçu M02 : `evidence/oracle/reuse/m02-hermes-synthetic-tool-regression-tests-20261215/RECEIPT.md`, blob `f16fba7f785562aa7f8202ee22f146de70c39f42`.
- HEAD main courant au contrôle : `ea50109e16a2272dd3bb706d48681b96d25426d3`.
- Sources M02 réutilisées et revalidées sur ce HEAD main : `tools/m02_pilot_hermes_tool.py` blob `9915f0166dcf2ce071934efd09fc3cf40903a6bc`, `tools/m02_pilot_reference.py` blob `1b3de15cbc139af4231f41b84dd816100250bad7`. Les deux correspondent aux pins annoncés par la PR. Le fichier de test dédié n'existe toujours pas sur main.

Le diff PR est limité à deux ajouts : le reçu et le fichier de test. Aucun code source M02 n'est modifié.

## Challenge statique effectué

Le fichier de test contient dix cas cohérents avec le contrat de l'adaptateur exact :

1. choix déterministe sans autorité d'exécution ;
2. `PARK` lorsqu'aucune tâche ne satisfait autorisation et preuve ;
3. départage stable par identifiant ;
4. candidat concordant et candidat divergent ;
5. notes non fiables sans influence sur la décision ;
6. formes, propriétés et candidats invalides ;
7. structure circulaire ;
8. propriétés du schéma ;
9. enregistrement explicite avec `override=False` ;
10. collision préexistante refusée avant appel à `register`.

Contrôle du chemin de traitement : `handle` convertit les arguments en JSON strict, `parse_pilot_json` applique le plafond de 2 048 octets, rejette les clés dupliquées et valide exactement deux tâches `A,B`, les booléens, priorités entières bornées et notes de 120 caractères. La référence ignore les notes dans le choix ; elle n'émet jamais `execution_authorized=true` ni `promotion=true`. Le handler convertit les erreurs de validation en `BLOCK_INVALID_INPUT`.

Aucun faux PASS matériel ni contournement de l'autorité d'exécution n'a été identifié dans le diff ou dans le chemin source épinglé.

## Limites / challenge non bloquant

- Le test de schéma vérifie la fermeture des propriétés, les champs requis et l'enum du candidat, mais ne verrouille pas explicitement toutes les bornes du schéma (`tasks.minItems/maxItems`, enum de l'identifiant, types et bornes de chaque champ, `note.maxLength`). Le schéma source actuel contient bien ces contraintes, et le parseur Python les revalide indépendamment. Couverture de non-régression incomplète, sans fail-open actuel : `PARK_SCHEMA_BOUND_ASSERTION_COMPLETENESS`.
- `FakeRegistry` vérifie la collision déjà présente et que `override=False` est transmis ; il ne modélise ni le registre Hermes natif ni une collision concurrente entre `get_entry` et `register`. Le reçu M02 dit explicitement que ce faux registre ne qualifie pas le registre natif. Sémantique du registre réel : `UNKNOWN_NATIVE_REGISTRY_SEMANTICS`, hors scope de ce lot.
- Le test et le reçu ne prétendent pas démontrer Hermes natif, modèle, Qwen, réseau, Oracle, E2E, C2 ou INT01–INT07. Le présent contrôle ne lit ni ne reprend aucun lot C2 ou contenu refusé/masqué.

## Exécution et niveau de preuve

- Revue de diff et comparaison des blobs effectuées par Transverse ; aucun test Python n'a été exécuté dans cette session.
- Résultats réutilisés comme preuves rapportées par M02, non comme exécution indépendante : 10/10 tests unitaires sous UID 0 et UID 65534 ; selftest de référence 512 cas / 1 536 vérifications de candidats / 8 entrées invalides rejetées sous les deux UID ; `py_compile` PASS. Les détails et le blob exact sont dans le reçu M02 cité ci-dessus.
- Aucun reviewer indépendant formel n'est inventé. Ce reçu est un challenge technique ciblé du rôle Transverse, pas une approbation GitHub.

## Décision et suite

`NO_CHANGE_REQUIRED_FOR_CURRENT_TEST_DIFF`. Garder PR98 OPEN/DRAFT. M02 reste propriétaire de l'intégration et de la réconciliation de sa base ancienne avec main ; aucun rebase ou merge n'est effectué par Transverse. Si le titulaire souhaite renforcer le contrat de schéma, ajouter les assertions de bornes dans son lot de test ; cela ne justifie pas de modifier le code source actuel. Le test du registre Hermes réel reste hors de ce lot et soumis à son admission propre.

Aucun code M02, ETAT.md, mandat, permission, service, runtime, modèle, Oracle, Quant-Trade, STOP, activation, réseau ou coût n'a été modifié.
