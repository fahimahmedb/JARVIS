# M02 — composition de la garde de forme TI06 dans le contrat complet

Date : 16 décembre 2026  
Statut : PASS_SCOPE_TI06_SHAPE_GUARD_FULL_SOURCE_COMPOSITION / PARK_ADOPTION_PENDING_DISTINCT_REVIEW

## Identités exactes

- Base de la branche evidence-only : main @ fd2dda84aaa7ec82e932d833ec1b0cce52aea3e2.
- Source TI06 : branche m02/ti06-context-cache-memory-evidence-contract-20261216 @ 8974c53e76245f7ddee287c9dbf49cb68de9e79d.
- Source challenge.py : blob d6d6b04428c594b593fa32596186c685f57ad604 ; SHA-256 082b9a5e4d214cbae8107a012088784c048d4a1c7a9f5a0f8243501e625b3bb4 ; 10 814 octets.
- Candidat v2 consommé : branche m02/ti06-malformed-run-shape-candidate-v2-20261216 @ 44ee964f297e937e8518c4e155d5e3d04725d911 ; script shape_guard_v2.py blob 50b7118abd7e79166bd5be1214a9332f1dddf66f.

## Question et méthode

Vérifier que les gardes de type proposées par le candidat v2 peuvent être ajoutées au contrat TI06 complet sans supprimer les contrôles existants. Le candidat v2 est explicitement un fragment source-derived, pas un remplacement du check_pair complet.

Le probe composition_probe.py épingle le commit et le chemin source, vérifie le Git blob et le SHA-256, reproduit deux exceptions du code initial, puis insère uniquement deux gardes :
1. check_run retourne UNKNOWN_RUN_SHAPE avant tout .get() si le run n'est pas un dict.
2. check_pair retourne UNKNOWN_RUN_SHAPE avant check_run si baseline ou candidate n'est pas un dict.

Aucune autre ligne du contrat source n'est modifiée. Les contrôles d'identité modèle/runtime/template/prompt/corpus/permissions, d'égalité des budgets, de coût, de fallback, de contexte servi et de qualité restent ceux de la source.

## Exécution réellement effectuée

- Environnement : CPython 3.13.5, Linux-6.18.64-x86_64-with-glibc2.41.
- Source exacte obtenue par lecture GitHub ; le Git blob et le SHA-256 ont été recalculés et concordent.
- Limite de matérialisation : aucun checkout Git local n'était disponible dans cette exécution ; l'adaptateur subprocess du probe a fourni les octets exacts déjà récupérés, au lieu d'exécuter un vrai git show local. Le script versionné utilise git show et est reproductible depuis un checkout contenant le commit source.
- Baseline : check_run(None) et check_pair avec baseline nulle lèvent chacun AttributeError avant correction.
- Après les deux gardes : les 15 cas source d'origine passent, les 7 mutations adverses restent rejetées et les 8 nouvelles formes malformées retournent les verdicts UNKNOWN attendus.
- Contre-exemples de préservation : mismatch model_id, runtime_id et prompt_sha256 retournent UNKNOWN_NOT_ISOLATED_ABLATION ; budget différent retourne UNKNOWN_NOT_EQUAL_BUDGET.

## Limites et décision

- Résultat limité à la composition déterministe sur source synthétique exacte. Aucun modèle, Hermes, Qwen, backend, cache/mémoire réel, performance, oracle humain, corpus final, holdout, runtime, endpoint, réseau, Oracle, Quant, projet réel, permission, service, seuil, coût ou activation n'a été utilisé.
- Aucun patch n'a été appliqué à la source TI06, au candidat v2, à main ou à ETAT.md.
- Cette exécution est une contre-épreuve M02 et non une revue indépendante par un reviewer distinct ; aucun APPROVE formel n'est revendiqué.
- C2 reste STOP / NON_EXECUTED. Aucune qualification de performance, de contexte réellement servi ou de niveau intellectuel n'est revendiquée.

Décision : PASS scoped pour la composition des deux gardes ; PARK pour intégration/adoption jusqu'à revue distincte. Ne pas remplacer le check_pair complet par le fragment v2.
