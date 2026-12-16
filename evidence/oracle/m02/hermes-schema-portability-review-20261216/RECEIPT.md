# M02 — proposition de contrat JSON Schema portable pour l'adaptateur Hermes

Date : 2026-12-16  
Statut : `PASS_SCOPE_M02_CROSS_DRAFT_SCHEMA_PROPOSAL` / `PASS_SCOPE_ADAPTER_NORMALIZATION_FIXTURE` / `PARK_NATIVE_PROVIDER_DIALECT_AND_SOURCE_PATCH`  
Branche evidence-only : `m02-review-hermes-schema-portability-20261216`  
Base main : `95fd80f21344ae825bf3ede04762ec0ef7a67ac0`

## Sources exactes

- `tools/m02_pilot_hermes_tool.py` : blob `9915f0166dcf2ce071934efd09fc3cf40903a6bc`.
- `tools/m02_pilot_reference.py` : blob `1b3de15cbc139af4231f41b84dd816100250bad7`.
- PR #98 reste `m02/hermes-synthetic-tool-regression-tests-20261215`, HEAD `2744335c606b4fc215f32ecb081bf0d2f8f60505`, OPEN/DRAFT ; aucune modification de cette branche.

## Proposition évaluée — aucun patch source appliqué

Le contrat actuel impose implicitement l'ordre A puis B dans `parse_pilot_json`, tandis que le schéma déclare deux items dont l'identifiant est `A` ou `B`, sans unicité. Une alternative portable consiste à :
1. conserver `minItems=2`, `maxItems=2` et l'énumération `id ∈ {A,B}` ;
2. ajouter deux contraintes `contains` sous `allOf`, l'une exigeant un item `id= A`, l'autre `id= B` ;
3. normaliser l'ordre A/B dans l'adaptateur avant d'appeler le parseur partagé.

Avec exactement deux items et les identifiants limités à A/B, les deux `contains` garantissent exactement un A et un B. L'ordre devient non sémantique ; le moteur de référence trie déjà par priorité puis identifiant. Le parseur de référence partagé reste inchangé.

## Vérification réellement exécutée

Environnement scratch : CPython 3.13.5, `jsonschema 4.26.0`.
- `py_compile` des deux snapshots et du probe — PASS.
- `python3 schema_portability_probe.py` — exit 0, 5/5 tests PASS.
- `Draft7Validator.check_schema` et `Draft202012Validator.check_schema` acceptent le schéma proposé.
- Les deux dialectes acceptent [A,B] et [B,A], refusent [A,A] et [B,B].
- L'adaptateur avec normalisation proposée accepte les deux permutations, refuse les doublons, conserve la décision de référence et maintient `execution_authorized=false` / `promotion=false`.
- Champs supplémentaires, booléen dans `priorite`, note trop longue et candidat de mauvais type restent refusés.

## Décision et limites

**Fait :** un contrat commun Draft 7 / 2020-12 peut exprimer l'existence exacte d'un A et d'un B avec `contains`, sans dépendre de `prefixItems` ou du tuple `items`.  
**Déduction :** normaliser l'ordre dans l'adaptateur est sémantiquement neutre pour le moteur déterministe existant.  
**Décision :** conserver PR98 DRAFT. Proposition à appliquer seulement après choix explicite du contrat par le titulaire ; aucune modification de PR98, de la référence partagée ou de main n'est effectuée ici.

Le validateur `jsonschema` local n'est pas le validateur du fournisseur Hermes. La prise en charge réelle de `contains` par le fournisseur, le registre Hermes natif et le modèle reste UNKNOWN ; aucun runtime Hermes/Qwen, réseau, Oracle, Quant, projet réel, droit, coût, C2, STOP ou corpus masqué n'a été sollicité.
