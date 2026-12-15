# Addendum — contrat du registre Hermes natif pour PR #98

Date : 2026-12-16 CET  
Sujet : `FINDING_SCHEMA_HANDLER_CONTRACT_MISMATCH`  
Reçu parent : commit `2af703f7256dc8e6558ad381a88660b80816f34a`, blob `8a028f8563d6be6266b3e91678f1dfe733e13fc4`.

## Sources primaires épinglées

Dépôt upstream `NousResearch/hermes-agent`, commit exact `750c82d8c6ea29fe0d431cd71d4baef86692eb64` :
- `tools/registry.py`, blob `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f` ;
- `tools/schemas.py`, blob `e91c576e565cc155c7a282cf9de2261e2e13ba24` ;
- `tools/arg_validation.py`, blob `d1084f91c1c7c5f24e129d0b8a407d164aa27288` ;
- `tools/calls.py`, blob `79bf9a7733e2b3cb90a476aca730400671137bb8`.

Ces quatre blobs correspondent aux identités déjà épinglées dans le handoff M02 ; aucune version mobile ou branche upstream différente n'a été substituée.

## Constat statique

1. `registry.register()` vérifie que le schéma et `schema["parameters"]` sont des dictionnaires, puis stocke le dictionnaire fourni dans `ToolEntry.schema`. Il ne valide pas les contraintes JSON Schema imbriquées.
2. `registry._definition()` expose ce schéma dans la définition fonctionnelle transmise au modèle ; `tools.schemas.get_tool_definitions()` compose la liste d'outils de l'appel API.
3. `tools.arg_validation.check_tool_args()` vérifie l'objet d'arguments, les noms de propriétés et les champs obligatoires à la racine. Il ne valide pas les valeurs des tableaux, l'ordre, l'unicité des identifiants, `minItems`, `maxItems` ou les contraintes `items`.
4. `registry.dispatch()` appelle cette validation superficielle puis le handler. Le handler M02 reste donc le garde local effectif pour le contrat des deux tâches.

Conséquence : les entrées [B,A], [A,A] et [B,B] acceptées par le schéma PR #98 ne sont pas rejetées par une validation locale complète du registre ; elles arrivent au handler, qui les refuse `BLOCK_INVALID_INPUT`. Le résultat Draft 7 / Draft 2020-12 du reçu parent est ainsi cohérent avec le chemin statique du registre.

## Portée et décision

**Fait confirmé :** le registre Hermes local n'effectue pas de validation complète des contraintes JSON Schema imbriquées.  
**UNKNOWN conservé :** le dialecte et les contraintes effectivement appliqués par le fournisseur de modèle lorsqu'il reçoit la définition d'outil. La source locale ne prouve pas ce comportement fournisseur.

**Décision inchangée :** `PARK_SCHEMA_ALIGNMENT_FIX_PENDING_PROVIDER_DIALECT`. Aligner soit le schéma avec un sous-ensemble fournisseur effectivement pris en charge, soit le handler avec un contrat explicitement indépendant de l'ordre, puis ajouter une régression. Ne pas modifier PR #98 avant confirmation du dialecte et revue distincte.

Aucun Hermes runtime, modèle, réseau, Oracle, Quant, projet réel, permission, service, coût, C2 ou lot masqué n'a été utilisé. Lecture statique de sources publiques épinglées uniquement ; aucun test upstream ni test de registre natif n'a été exécuté.
