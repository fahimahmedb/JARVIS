# M02 — revue statique distincte du fragment de garde de forme TI06 v2

Date : 16 décembre 2026
Verdict : PASS_SCOPE_TI06_V2_RUN_SHAPE_FRAGMENT_STATIC_REVIEW / NO_NEW_FINDING_IN_SCOPED_FRAGMENT / PARK_FULL_CONTRACT_INTEGRATION

## Sujet et identités

Revue du candidat evidence-only v2 de garde de forme, sans modification du candidat, de la source TI06, de main ou d'ETAT.md.

- Main courant à la reprise : `e3d24f655bdb141cc1ce22b7dcad832226e2c17e`.
- Candidat v2 : branche `m02/ti06-malformed-run-shape-candidate-v2-20261216`, HEAD `44ee964f297e937e8518c4e155d5e3d04725d911`.
- Base du candidat : single-mechanism `2254ae63e6e04b4ccd680af2bfdc7b525932c390` ; comparaison 3 commits ahead / 0 behind, trois artefacts evidence-only.
- Helper `shape_guard_v2.py` : blob `50b7118abd7e79166bd5be1214a9332f1dddf66f`.
- Reçu candidat : blob `42cadc8281e18ad08b40f6580a74e8f2c6a917fa`.
- Journal candidat : blob `70729a747b470ffec1da18353512c4a8df345ac2`.
- Source TI06 complète : commit `8974c53e76245f7ddee287c9dbf49cb68de9e79d`, blob `d6d6b04428c594b593fa32596186c685f57ad604`.

## Revue du fragment

Lecture statique du helper et du journal ; aucun test n'a été rejoué par ce reviewer.

- `check_mechanism` refuse un run non-dict avant tout accès, conserve l'exclusion mutuelle cache/mémoire et exige les champs de provenance attendus.
- `check_run` refuse un run non-dict avant `.get()`, puis exige les identifiants textuels non vides et délègue au prédicat single-mechanism.
- `check_pair` exige une paire dict avec exactement `baseline` et `candidate`, puis vérifie que les deux membres sont des dict avant tout appel à `check_run`.
- Le prédicat vérifie baseline sans mécanisme, candidat cache ou mémoire, conditions baseline/candidate et même case_id.
- Le journal rapporte 14/14 cas attendus, dont contrôles positifs cache/mémoire, mélange refusé, null/listes, paire malformée et paire nominale. Résultat réutilisé comme preuve du producteur, pas revendiqué comme exécution de ce reviewer.

Aucun défaut nouveau n'a été trouvé dans le fragment pour la garde de forme et la séparation de mécanisme.

## Limites de portée

Le candidat v2 est explicitement un fragment et ne remplace pas le `check_pair` complet. Il ne vérifie pas à lui seul l'égalité model/runtime/template/prompt/corpus/permissions, l'égalité des budgets, les coûts, le fallback/réseau, le contexte réellement servi, l'oracle qualité ni les observations de ressources. Ces contrôles restent dans le contrat complet original et ne doivent pas être perdus par substitution.

La composition full-source existante a été revue séparément : son probe insère manuellement deux gardes équivalentes par `source.replace()`, mais ne charge ni ne vérifie le blob `shape_guard_v2.py`. Son PASS vaut pour ces deux gardes manuelles, pas pour une consommation directe du candidat v2. Voir reçu distinct `m02/ti06-composition-candidate-consumption-review-20261216`, commit `672e874242fe17e44daf01aa5247861c2bb0a2c7`.

Le hash de provenance reste syntaxique ; aucune authenticité de reçu, fraîcheur réelle du cache, mémoire réelle ou effet de performance n'est établi.

## Décision et non-actions

- PASS limité à la revue statique du fragment v2.
- PARK de toute adoption comme remplacement du contrôleur complet et de toute revendication de performance.
- Prochain geste : si l'intégration complète est souhaitée, pinner et consommer réellement le blob v2 dans le probe d'intégration, préserver tous les contrôles du contrat original et faire exécuter/revoir la suite complète ; sinon qualifier le probe existant de composition manuelle équivalente.
- Aucun modèle, Hermes, Qwen, backend, cache/mémoire réel, performance, oracle humain, corpus final, holdout, runtime, endpoint, réseau, Oracle, Quant, projet réel, permission, service, seuil, coût ou activation utilisé.
- Aucun source TI06, candidat v2, main ou ETAT.md modifié. C2 reste STOP / NON_EXECUTED.

Revue menée dans un fil M02 distinct. Ce reçu n'est pas une review GitHub formelle ni un APPROVE ; l'identité GitHub du commit reste celle du compte connecté et ne prouve pas à elle seule une indépendance humaine.
