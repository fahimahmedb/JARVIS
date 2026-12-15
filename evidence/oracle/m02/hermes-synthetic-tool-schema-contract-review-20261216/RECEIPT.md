# M02 — contre-épreuve de conformité schéma / handler de l'adaptateur Hermes synthétique

Date : 2026-12-16 CET  
Statut : `PASS_SCOPE_M02_SYNTHETIC_ADAPTER_FAIL_CLOSED` / `FINDING_SCHEMA_HANDLER_CONTRACT_MISMATCH` / `PARK_SCHEMA_ALIGNMENT_PENDING_NATIVE_DIALECT`  
Branche evidence-only : `m02-review-hermes-synthetic-tool-schema-contract-20261216`  
Base main : `8066db88b244ffcc6cfc25a9bd2bf96dd130f06a`

## Sujet exact et réconciliation

PR #98 `m02/hermes-synthetic-tool-regression-tests-20261215`, HEAD `2744335c606b4fc215f32ecb081bf0d2f8f60505`, OPEN/DRAFT. Comparaison au main courant : 2 commits ahead / 48 behind ; diff limité à l'ajout du test `tests/test_m02_pilot_hermes_tool.py` et de son reçu. Aucun code source produit n'est modifié par PR #98.

Sources exactes relues :
- `tools/m02_pilot_reference.py`, blob `1b3de15cbc139af4231f41b84dd816100250bad7`.
- `tools/m02_pilot_hermes_tool.py`, blob `9915f0166dcf2ce071934efd09fc3cf40903a6bc`.
- test PR #98 `tests/test_m02_pilot_hermes_tool.py`, blob `61593a685a3012ea1554ad6795f59b483ee02537`.

Les deux blobs source ont été reconstitués dans le scratch Python et leur Git blob SHA-1 recalculé exactement ; les identités concordent.

## Contre-épreuve exécutée

Environnement : CPython 3.13.5 ; jsonschema 4.26.0. Le `SCHEMA["parameters"]` exact de la source a été validé avec Draft 7 et Draft 2020-12. Le handler exact, chargé à partir des deux blobs source épinglés, a ensuite été appelé sur les mêmes fixtures.

| Fixture | JSON Schema | Handler |
|---|---|---|
| Ordre nominal [A, B] | ACCEPT | REFERENCE_ONLY, décision B |
| Ordre inversé [B, A] | ACCEPT | BLOCK_INVALID_INPUT |
| Deux identifiants A | ACCEPT | BLOCK_INVALID_INPUT |
| Deux identifiants B | ACCEPT | BLOCK_INVALID_INPUT |

Sortie structurée du challenge : SHA-256 `eab64a6c68d47f95c0bb1dadf49f6d83d1e495985aa1055194bef2614a1a090d`.

Le test existant `test_schema_restricts_tool_and_task_fields` vérifie les champs obligatoires, `additionalProperties` et l'enum du candidat ; il ne confronte pas le validateur de schéma au handler. Le test des formes invalides vérifie le refus du handler, pas le refus préalable par le schéma.

## Conclusion et limites

**Fait :** sous Draft 7 et Draft 2020-12, le schéma accepte trois classes d'entrées que le handler refuse.  
**Risque observé :** incohérence de contrat et rejet évitable d'appels pourtant déclarés conformes au schéma.  
**Protection démontrée :** le handler refuse ces entrées avec `BLOCK_INVALID_INPUT` ; aucun candidat n'est exécuté et aucune autorité n'est accordée. Aucun risque d'exécution ou de promotion n'a été observé dans ce lot.

**UNKNOWN :** dialecte et sous-ensemble JSON Schema effectivement pris en charge par le registre Hermes natif épinglé. Le faux registre de PR #98 et les validateurs Python ne prouvent pas ce comportement natif.

**Décision :** `PARK_SCHEMA_ALIGNMENT_FIX_PENDING_NATIVE_DIALECT_CONFIRMATION`. Ne pas modifier PR #98 ni les sources sur la seule base de ce test de dialecte ; conserver la PR en DRAFT. Après identification du dialecte natif dans la source Hermes épinglée ou une recette déjà admise, aligner le schéma et le handler par la correction minimale, puis ajouter une régression dédiée. Aucun lancement Hermes, modèle, réseau, Oracle, Quant, projet réel, permission, service, coût, C2 ou lot masqué.

Cette contre-épreuve est un challenge technique M02 ; elle ne constitue pas une revue GitHub formelle par un reviewer distinct. PR #98 avait 0 revue et 0 commentaire inline au contrôle.
