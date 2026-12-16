# M02 — revue statique distincte de l'exception dynamic_schema_overrides Hermes

Date : 16 décembre 2026
Verdict : PASS_SCOPE_SOURCE_DERIVED_REPRODUCTION_AND_STATIC_REVIEW / FINDING_CONDITIONAL_ARGUMENT_GATE_FAIL_OPEN / PARK_UPSTREAM_PATCH_AND_RUNTIME_EVIDENCE

## Sujet et identités

Revue de la preuve DEV M02 du comportement fail-open de la validation des arguments Hermes. Le pin est un candidat source ; aucune activation ou utilisation runtime JARVIS n'est présumée.

- Pin Hermes examiné : `750c82d8c6ea29fe0d431cd71d4baef86692eb64`.
- `tools/arg_validation.py` : blob `d1084f91c1c7c5f24e129d0b8a407d164aa27288`.
- `tools/registry.py` : blob `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f`.
- `tools/delegate_task_tool.py` : blob `20076fe02256e9c99d597086df70a6050823c857`.
- `agent/subagents/config.py` : blob `181dd0bfc81691d9bce1065f1d0fefc2de591727`.
- `hermes_cli/config.py` : blob `68b365aa5374b030ce43abe93142a90231ad425a`.
- `hermes_cli/config_backend.py` : blob `968fe45905b57a7c0fd205d92f5abe8a721631a2`.
- Preuve M02 : branche `m02/hermes-dynamic-schema-exception-repro-20261216`, HEAD `f3fa669e4a1996b19546a7a0faef7eb95a5b0f3e`.
- Probe : blob `b773c88c1702c8119db2b0669b87f3f5d276f28f`.
- Journal : blob `5e1b14db5b563cfc8aaf25b71ed38e10d29a2e47`.
- Reçu : blob `23fdc9e64c0c6cecbf4e74b4fd5dcb24b7a34d4f`.
- `SHA256SUMS` : blob `4d3e2d8760e6f4a8cc7f42e18ac0c8129c9b9e10`.

## Réconciliation amont

Le HEAD amont courant re-vérifié est `f62d4c15b75469fa7724beeb0172493f7a120845`, 11 commits au-delà du HEAD examiné lors du précédent recheck M02 (`1c6fccb49390dbf70102a4abb7318cba922833d2`). Le diff de ces 11 commits ne touche que `plugin-catalog/byparr-plus.yaml` ; les fichiers `arg_validation.py` et `registry.py` pertinents restent inchangés dans cet intervalle. Ce HEAD amont n'est pas le pin JARVIS et ne prouve aucune activation.

## Revue du chemin source

- Pour un `ToolEntry` non builtin et un schéma fermé (`additionalProperties: false`), `_closed_schema_refusal` évalue le callback quand des arguments inconnus sont présents.
- `_served_parameters` capture l'exception du callback et retourne `None`.
- `_closed_schema_refusal` traite ensuite `served is None` comme une raison de ne pas refuser.
- Pour une entrée non builtin, `_closed_parameters` retourne `None`; `check_tool_args` termine alors sans refus.
- `ToolRegistry.dispatch` appelle ensuite le handler lorsque le contrôle d'arguments n'a pas produit de refus.

Le chemin est donc fail-open conditionnel : l'exception du callback peut neutraliser le refus d'un argument inconnu pour un outil tiers à schéma fermé. Le registre accepte un paramètre `dynamic_schema_overrides` et classe les entrées non builtin séparément. La recherche du dépôt n'a pas trouvé de callsite MCP/plugin stock actuel utilisant ce callback ; l'existence d'un plugin tiers réel qui le fournit reste UNKNOWN.

Le callsite builtin `delegate_task` enregistre bien `_build_dynamic_schema_overrides`, qui appelle les fonctions de configuration et `schema_extension`. Le code inspecté ne démontre pas qu'un callback réel échoue en usage normal ni qu'un handler accepte ensuite une opération effective. La même configuration peut aussi faire échouer le handler ; aucun effet secondaire n'est prouvé.

## Revue de la reproduction

Le probe embarque les sources exactes au pin, vérifie les empreintes, et exerce un harness source-derived avec callback synthétique. Le journal rapporte 14/14 assertions sur les cas d'exception/retour None, schéma fermé MCP et garde builtin d'arguments obligatoires. Aucun test n'a été rejoué par ce reviewer ; les sources et le journal ont été relus aux blobs exacts.

Portée valide : reproduction de la branche de contrôle conditionnelle avec un callback synthétique et source épinglée. Limites : pas de plugin stock réel, pas de callback réel qui échoue, pas d'exécution Hermes, pas de handler métier qui réussit après le bypass, pas d'effet réel. Le test ne démontre donc pas une exploitation ou un impact runtime.

## Décision

- PASS scoped de la revue source/reproduction : la branche fail-open est réelle si un callback dynamique d'un outil non builtin lève ou retourne un état indisponible.
- Finding conservé : refus fermé neutralisé par `served is None` ; le comportement est conditionnel à la présence d'un callback dynamique tiers et à son échec.
- PARK du correctif amont, de l'adoption JARVIS et de toute revendication d'impact runtime tant que la voie d'enregistrement tierce et un callback/handler effectif ne sont pas démontrés.
- Correctif amont éventuel à faire séparément : distinguer « schéma dynamique légitimement ouvert » de « échec de calcul du schéma », et refuser fail-closed sur erreur lorsque le schéma statique est fermé ; ajouter des tests séparant callback qui ouvre volontairement le schéma et callback qui lève. Aucun patch amont n'est proposé ni appliqué ici.

## Non-actions et limites

Aucun modèle, Hermes runtime, Qwen, endpoint, réseau, MCP réel, plugin réel, Oracle, Quant, projet réel, permission, token, coût, installation, service ou activation n'a été utilisé. Aucun fichier source amont, pin JARVIS, main ou ETAT.md modifié. C2 reste STOP / NON_EXECUTED.

Revue menée dans un fil M02 distinct. Ce reçu n'est pas une review GitHub formelle ni un APPROVE ; l'identité GitHub du commit reste celle du compte connecté et ne prouve pas à elle seule une indépendance humaine.
