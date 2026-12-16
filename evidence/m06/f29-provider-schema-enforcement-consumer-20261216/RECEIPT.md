# M06 — frontière d'application des schémas outils sur F29

Date: 2026-12-16  
Verdict: PASS_SCOPE_M06_PROVIDER_SCHEMA_ENFORCEMENT_BOUNDARY_REVIEW / NO_CHANGE_REQUIRED_TO_PR98_PROPOSAL / BLOCK_NATIVE_HANDLER_ARGUMENT_VALIDATION / PARK_F29_RUNTIME_INTEGRATION

## Sources consommées

- PR98 M02, branche evidence-only `m02-review-hermes-schema-portability-20261216`, HEAD `f7c491720b985e2ab395ac95418b0c70fc94d6be`.
- Reçu M02 blob `ba5d310945a56fbbade0d16e51713500839fb8fc`; adaptateur `m02_pilot_hermes_tool.py` blob `9915f0166dcf2ce071934efd09fc3cf40903a6bc`; référence `m02_pilot_reference.py` blob `1b3de15cbc139af4231f41b84dd816100250bad7`; probe blob `7a77d7662564b28571d76c17f7b47ff29515530c`; terminal blob `8e77ce46d78046b87c686b98ed6788e13224da54`.
- Note M02 #7755282474 sur llama.cpp 0.7.0-dev b11742, commit upstream `4c3c5810f87efe177949f1b85ae509d38a2a311f`; sources server-common.cpp `5577c339dbc02c8fc33234f575797656f3709b19`, common/chat.cpp `99ed74faf7a9f0c6ec14ef3cd5471b271aa2f151`, server-task.cpp `3f30da2cd6f5007ec038dfcc84064cfcd2834a35`, server-schema.cpp `54e126aa0c3572895042cd0a8c4faf4a0eb0b9f7`.
- Candidate M04 guard: branch `m04/controller-m03-project-binding-20261216`, HEAD `5ae667f920f9b87b2d24045b61520e4eb854ec7d`, controller blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`, tests blob `4aca563e93969bab07b9b9713072bf7b6648f237`.
- Crosswalk M06 M04→Hermes antérieur: commit `f2c1b44a0b9cdfdbf8059e079a21230c0c14b68f`, review blob `3a2ca97e6ec4ca6fd5ec244aefdd5153e367511d`.
- Source pins: SOURCE_PINS.json, blob f30663629f21ee48ef71517290514ded53b15d8e.

## Faits et implications

PR98 propose un schéma portable Draft 7 / 2020-12 utilisant deux contraintes contains pour exiger exactement un A et un B, puis une normalisation d'ordre dans l'adaptateur. Le probe local M02 rapporte 5/5 tests avec jsonschema 4.26.0; aucun patch source n'est appliqué, PR98 reste OPEN/DRAFT et aucun runtime fournisseur n'est testé.

La note provider M02 #7755282474 établit une frontière plus importante pour F29 : llama.cpp transmet function.parameters au template, mais ne valide pas côté serveur les arguments générés contre le JSON Schema de l'outil. La voie json_schema/response_format est distincte. La conformité du template Qwen et du modèle reste UNKNOWN.

L'adaptateur de référence M02 possède bien un handler fail-closed qui vérifie les clés puis appelle parse_pilot_json; le test PR98 exerce ce handler synthétique. Mais aucun élément ne démontre que le binder M04→Hermes de F29 route effectivement find_many vers un handler équivalent. Le garde M04 candidat consommé précédemment vérifie le scope projet et le latch STOP; il ne constitue pas une preuve de validation complète des arguments find_many. Le crosswalk M06 demeure statique, sans binder/dispatch.

## Décision M06

NO_CHANGE_REQUIRED_TO_PR98_PROPOSAL. Ne pas compter sur le schéma fournisseur comme barrière d'exécution. Pour F29, la validation fail-closed doit être dans le handler réellement appelé avant toute construction de transport ou lecture.

BLOCK_NATIVE_HANDLER_ARGUMENT_VALIDATION tant que le binder M04 réel n'a pas été exercé avec arguments valides et invalides: champ manquant, champ supplémentaire, doublon A/A ou B/B, type/range invalide, candidat inconnu, mauvais scope, STOP/UNKNOWN et HEAD périmé. Vérifier qu'aucun transport n'est construit sur les refus et que la deregistration nettoie le registre. La provenance/fraîcheur du scope M03, STOP/quiescence et admission modèle M02 restent des gates distincts. F29 runtime reste PARK.

## Limites

M06 n'a pas rejoué les 5 tests PR98 ni exécuté llama.cpp, Hermes/Qwen, le handler M04 natif, Oracle, Quant ou un projet réel. Aucun patch, merge, activation, permission, secret, coût ou STOP modifié. Revue consommateur seulement, sans QA indépendante revendiquée.
