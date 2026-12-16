# M02 — contre-épreuve TI07 sur le contrôleur complet

Date : 16 décembre 2026  
Statut : FINDING_TI07_FULL_SOURCE_GUARD_GAPS / PASS_SCOPE_TI07_SCRATCH_GUARD_REHEARSAL / PARK_V2_INTEGRATION_AND_ADDITIONAL_GUARDS

## Identités exactes

- Source : commit 0d8b9899a16308bdb3fe651042f6f2618592cb1f, chemin evidence/oracle/m02/ti07-domain-scope-claim-evidence-gate-20261216/challenge.py, blob 079714c2f8ec08310618782478ffa3f857bc25f4, SHA-256 812758d6c0e7a9f4e1305dec11b73889cbeaeee5a6035c71519376e0a0562ae1.
- Candidat v2 : commit 1ac466ed98819fa6485bfa2ac348f2571d4ffef5, script corrected_predicates_v2.py blob 479a92f544d2ce5149132dbba5d636347e3179bd.
- Base de la branche evidence-only : main @ 9ff3371939852038c6c3986a1ada93cae6b41fca.

## Constat sur le source complet

Le test source d'origine reste 21/21 dispositions et 8/8 mutations adverses. Une contre-épreuve additionnelle démontre néanmoins :
- 5 entrées malformées provoquent TypeError avant un verdict UNKNOWN : claim.level non hashable, reliability.statistic non hashable, metric_axes contenant un objet non hashable, rater ID non hashable, author ID non hashable.
- 7 entrées malformées ou non finies sont acceptées comme dossier complet : horizon NaN, horizon infini, critical_failure égal à 1, critical_failure absent, ID évaluateur composé d'espaces, ID auteur composé d'espaces, ID arbitre tiers composé d'espaces.

Le candidat v2 est un ensemble de prédicats fragmentaires, pas une intégration dans check(). Sa lecture statique confirme des gardes pour horizon, IDs évaluateurs/auteurs et arbitre tiers, mais aucune garde dédiée pour claim.level, reliability.statistic, les éléments de metric_axes ou le type/présence de critical_failure. Aucun de ces helpers n'est appelé par le check() source. Même les cas que les helpers v2 savent traiter restent donc présents tant que l'intégration n'a pas lieu.

## Correction minimale en scratch et vérification

Un wrapper de prévalidation scratch-only ajoute des gardes de type avant les opérations set()/membership, exige un horizon fini strictement positif et un critical_failure booléen explicite. Il ne modifie ni la source ni le candidat, ne prétend pas intégrer la qualification humaine v2 et conserve le reste du check() original.

Résultats CPython 3.13.5 :
- source original : 21/21 cas et 8/8 mutations ;
- source original + contre-épreuves : 5/5 exceptions TypeError et 7/7 faux PASS reproduits ;
- wrapper scratch : 21/21 cas originaux, 8/8 mutations et 12/12 nouvelles contre-épreuves retournent les verdicts UNKNOWN attendus.

Le probe a reçu les octets source exacts via GitHub ; le Git blob et le SHA-256 ont été recalculés. Aucun checkout Git local n'était disponible : l'adaptateur subprocess du probe a été simulé avec ces octets exacts au lieu d'exécuter un vrai git show local. Le script versionné utilise git show et est reproductible depuis un checkout contenant le commit source.

## Limites et décision

Le wrapper ne prouve ni l'identité ni la qualification réelles des évaluateurs, de la référence ou de l'arbitre. Le candidat v2 exige aussi human, qualified et qualification_receipt_sha256 sur les évaluateurs ; ces champs ne figurent pas dans les fixtures source actuelles et leur raccord nécessite une intégration explicite. Les hashes de reçus ne prouvent pas leur authenticité. Aucun modèle, Hermes, Qwen, runtime, évaluateur humain réel, référence réelle, corpus final, holdout, Oracle, Quant, projet réel, permission, service, seuil, coût ou activation n'a été utilisé.

Aucun patch n'a été appliqué à la source TI07, au candidat v2, à main ou à ETAT.md dans ce lot. Cette contre-épreuve est un contrôle M02, pas une revue indépendante par un reviewer distinct ; aucun APPROVE formel n'est revendiqué. C2 reste STOP / NON_EXECUTED.

Décision : garder le candidat v2 en PARK ; compléter les gardes level/statistic/metric_axes/critical_failure, intégrer les helpers dans le check complet, puis refaire la suite complète et une revue distincte. Ne pas revendiquer de niveau N1–N5.
