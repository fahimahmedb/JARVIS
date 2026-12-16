# M02 — frontière d'application des schémas d'outils dans llama.cpp

Date : 2026-12-16. Revue statique de sources upstream épinglées ; aucun test runtime.
Verdict : `PASS_SCOPE_LLAMA_TOOL_SCHEMA_TRANSMISSION_ONLY` / `FINDING_NO_SERVER_SIDE_TOOL_ARGUMENT_SCHEMA_VALIDATION` / `UNKNOWN_QWEN_TEMPLATE_COMPLIANCE` / `PARK_PROVIDER_BEHAVIOR_TEST`.

## Identités exactes

- Main de base : `a9d71a42c846b93c33b80e738a2a57f4713177af`.
- Reçu M02 du Qwen dédié : blob `6984b2c9158d5ba76cbbc31d2cc7036fbc4c8508`, qui identifie `llama.cpp 0.7.0-dev b11742`, commit affiché `4c3c5810f`.
- Le SHA complet `4c3c5810f87efe177949f1b85ae509d38a2a311f` a été résolu et relu dans l'objet commit public `ggml-org/llama.cpp`. Le préfixe correspond au reçu M02 et à la référence documentaire de la proposition PR #5.
- PR #98 reste OPEN/DRAFT, HEAD `2744335c606b4fc215f32ecb081bf0d2f8f60505`, aucune revue GitHub enregistrée.
- Addendum M02 Hermes/registry déjà publié : commit `0d761a666e0cbae40fa1e6551a6443ba599a7f59`.

## Sources upstream épinglées et lecture ciblée

Au commit `4c3c5810f87efe177949f1b85ae509d38a2a311f` :
- `tools/server/server-common.cpp`, blob `5577c339dbc02c8fc33234f575797656f3709b19`, lignes 1281–1401 ;
- `tools/server/server-chat.cpp`, blob `a3a4ea152fb392cfeed6e1b73cec17820d31113c`, lignes 548–560 ;
- `common/chat.cpp`, blob `99ed74faf7a9f0c6ec14ef3cd5471b271aa2f151`, lignes 527–585, 1290–1395 et 1019–1035 ;
- `tools/server/server-task.cpp`, blob `3f30da2cd6f5007ec038dfcc84064cfcd2834a35`, lignes 540–575 et 645–675 ;
- `tools/server/server-schema.cpp`, blob `54e126aa0c3572895042cd0a8c4faf4a0eb0b9f7`, lignes 251–285 ;
- `common/json-schema.cpp`, blob `6898840e7d1f791fed78abc8609a89ffaa0429ae`, lignes 174–196 et 227–300.

## Constats statiques

1. **Transmission du schéma d'outil.** `common_chat_tools_parse_oaicompat()` lit `function.parameters` et le sérialise en chaîne JSON dans `common_chat_tool.parameters`. `common_chat_templates_apply_jinja()` reconstruit les définitions et les place dans `params.tools`, ensuite rendues par le template de chat. Le schéma est donc transmis au template ; ce chemin ne le valide pas.
2. **Pas de validation post-génération par le serveur.** Le parseur de messages vérifie la forme du tool call, le type, le nom et la présence des arguments. `func_args_not_string()` convertit les arguments JSON textuels en objet JSON ; le chemin `server-task.cpp` réémet les arguments. Aucun de ces chemins ne valide les valeurs contre `function.parameters`, notamment `items`, `minItems`, `maxItems`, l'ordre ou l'unicité.
3. **Grammaire distincte.** Le convertisseur `json_schema_to_grammar()` est appelé pour le champ de requête `json_schema` / `response_format`. Ce champ est distinct de `tools[].function.parameters`. Le chemin OpenAI-compatible refuse un champ `grammar` personnalisé quand des outils sont actifs ; il ne transforme pas automatiquement les paramètres des outils en grammaire.
4. **Limite.** Le template Jinja embarqué dans les poids Qwen peut présenter et interpréter la définition d'outil. Son contenu exact et le respect effectif par Qwen des contraintes imbriquées n'ont pas été inspectés ni exécutés ici. La conformité du modèle reste donc UNKNOWN.

## Décision pour PR #98

- Fait établi au pin : le serveur llama.cpp ne fournit pas de garde indépendante contre des arguments d'outil qui violent le JSON Schema déclaré. Les schémas sont transmis au template ; le parsing des arguments ne vaut pas validation.
- Conséquence : le handler Hermes/M02 doit rester la frontière fail-closed pour les contraintes métier et les formes imbriquées. Ne pas compter sur `items`, `uniqueItems` ou l'ordre déclaré comme protection d'exécution.
- L'alignement schéma/handler reste à résoudre selon le contrat voulu : soit documenter le schéma comme indication au modèle et conserver un handler strict, soit choisir un contrat réellement indépendant de l'ordre et le tester. Ne pas modifier PR #98 sur la seule hypothèse que le modèle respecte le schéma.
- L'UNKNOWN fournisseur est réduit mais non levé : absence de validation serveur démontrée ; comportement du template et du modèle non démontré. Un test Qwen réel serait une autre qualification et n'est pas autorisé/requis ici. PR #98 reste DRAFT ; aucune revue indépendante ni approbation revendiquée.

## Limites et non-actions

Lecture statique seulement. Aucun test upstream, aucun lancement Hermes/Qwen, aucune inférence, aucun endpoint, aucun réseau de runtime, Oracle, Quant, projet réel, corpus final, permission, service, coût, activation, merge ou patch exécuté/modifié. C2 reste STOP / NON_EXECUTED ; aucun lot masqué ou refusé consulté, rejoué ou modifié. Aucun changement de `main`, `ETAT.md`, PR #98 ou du code produit.
