# M06 — F29, frontière JSON Schema fournisseur et handler natif (corrigé)

Date: 2026-12-16  
Verdict: PASS_SCOPE_M06_PROVIDER_SCHEMA_ENFORCEMENT_BOUNDARY_REVIEW / NO_CHANGE_REQUIRED_TO_PR98_TEST_DIFF / PARK_SCHEMA_BOUND_ASSERTION_COMPLETENESS / UNKNOWN_NATIVE_REGISTRY_SEMANTICS / PARK_F29_RUNTIME_INTEGRATION

## Correction d'identité

La première version du reçu M06 confondait deux artefacts distincts : la branche de proposition de portabilité du schéma (`m02-review-hermes-schema-portability-20261216`, HEAD `f7c491720b985e2ab395ac95418b0c70fc94d6be`) et la branche réelle du diff PR98 (`m02/hermes-synthetic-tool-regression-tests-20261215`, HEAD `2744335c606b4fc215f32ecb081bf0d2f8f60505`). Cette version les distingue explicitement et consomme aussi le challenge Transverse #7755509112.

## Sources exactes

- Proposition de portabilité : reçu blob `ba5d310945a56fbbade0d16e51713500839fb8fc`, probe blob `7a77d7662564b28571d76c17f7b47ff29515530c`, 5/5 tests jsonschema locaux rapportés; proposition sans patch source.
- PR98 réel : branche `m02/hermes-synthetic-tool-regression-tests-20261215`, HEAD `2744335c606b4fc215f32ecb081bf0d2f8f60505`, base `8e116f53d2c149acfb7e384b2e7a4f5afac99a83`; reçu M02 blob `f16fba7f785562aa7f8202ee22f146de70c39f42`; test `tests/test_m02_pilot_hermes_tool.py` blob `61593a685a3012ea1554ad6795f59b483ee02537`.
- Sources M02 inchangées sur main `ea50109e16a2272dd3bb706d48681b96d25426d3`: adaptateur `tools/m02_pilot_hermes_tool.py` blob `9915f0166dcf2ce071934efd09fc3cf40903a6bc`, référence `tools/m02_pilot_reference.py` blob `1b3de15cbc139af4231f41b84dd816100250bad7`.
- Challenge Transverse : commit `d1c8d08df35873795f006cb28f71ebfd851c46cb`, reçu blob `8c440b5798457a0435298c14c080fa200ba944d3`.
- Frontière fournisseur M02 #7755282474 : upstream commit llama.cpp `4c3c5810f87efe177949f1b85ae509d38a2a311f`; sources server-common.cpp `5577c339dbc02c8fc33234f575797656f3709b19`, common/chat.cpp `99ed74faf7a9f0c6ec14ef3cd5471b271aa2f151`, server-task.cpp `3f30da2cd6f5007ec038dfcc84064cfcd2834a35`, server-schema.cpp `54e126aa0c3572895042cd0a8c4faf4a0eb0b9f7`.
- Candidate M04 scope guard : branche `m04/controller-m03-project-binding-20261216`, HEAD `5ae667f920f9b87b2d24045b61520e4eb854ec7d`, controller blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`, test blob `4aca563e93969bab07b9b9713072bf7b6648f237`.
- Crosswalk M06 antérieur : commit `f2c1b44a0b9cdfdbf8059e079a21230c0c14b68f`, review blob `3a2ca97e6ec4ca6fd5ec244aefdd5153e367511d`.
- Pins corrigés : SOURCE_PINS.json, blob `e355a657a95ae2188647840ce25e21978dc4b107`.

## Faits, preuves rapportées et limites

Le vrai diff PR98 ajoute le fichier de test et le reçu seulement; les sources M02 sont inchangées. Le challenge Transverse identifie dix tests cohérents couvrant décisions synthétiques, notes non fiables, entrées invalides/circulaires et collision préexistante. Il ne trouve pas de faux PASS matériel dans le diff. M02 rapporte 10/10 tests sous UID 0 et UID 65534, selftest 512 cas / 1 536 vérifications / 8 entrées invalides rejetées sous les deux UID et py_compile PASS. Ces exécutions sont rapportées par M02; Transverse n'a exécuté aucun test Python indépendamment.

Le handler M02 exact convertit les arguments en JSON strict, impose le plafond 2 048 octets, rejette les clés dupliquées et valide exactement deux tâches A/B, les booléens, priorités entières bornées et notes de 120 caractères. Les erreurs deviennent BLOCK_INVALID_INPUT. Le test de schéma n'assert pas toutes les bornes par champ, mais le schéma source les contient et le parseur les revalide : PARK_SCHEMA_BOUND_ASSERTION_COMPLETENESS, sans fail-open actuel démontré.

La note provider M02 indique que llama.cpp transmet function.parameters au template mais ne valide pas côté serveur les arguments générés contre le JSON Schema de l'outil; json_schema/response_format est une voie distincte. La conformité du template Qwen et le comportement runtime restent UNKNOWN.

Le faux registre PR98 vérifie la collision préexistante et override=False, mais ne prouve ni le registre Hermes natif ni les collisions concurrentes : UNKNOWN_NATIVE_REGISTRY_SEMANTICS. Le garde M04 candidat vérifie scope/latch, pas le schéma d'arguments find_many. Aucun lien n'est démontré entre le binder M04→Hermes et le handler fail-closed M02.

## Décision M06

Le handler M02 synthétique démontre une validation fail-closed à son propre niveau. Cela ne prouve pas que le binder M04 réel de F29 l'appelle, ni que le registre Hermes natif applique les mêmes sémantiques. Le fournisseur ne doit pas être considéré comme la barrière.

F29 reste PARK. BLOCK pour la preuve de liaison handler natif tant que le binder M04 réel n'a pas été exercé avec arguments valides/invalides, refus avant transport, collision registre, concurrence et deregistration. Garder séparément la provenance/fraîcheur du scope M03, STOP/quiescence et admission modèle M02. PR98 reste OPEN/DRAFT; aucun merge, patch ou promotion.

## Limites d'autorité

M06 n'a pas rejoué les tests PR98, exécuté llama.cpp, Hermes/Qwen, le handler M04 natif, Oracle, Quant ou un projet réel. Aucun code, permission, secret, STOP, activation ou coût modifié. Revue consommateur seulement, sans QA indépendante revendiquée.

Cette version supersède le reçu initial de la branche M06 `m06/f29-provider-schema-enforcement-consumer-20261216`, commit `93ee737f7961e78153b517ede487f13a7eff5a58`.
