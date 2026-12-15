# M02 — audit de validité des sources de départ M02-INT

Date : 2026-12-15  
Statut : `PASS_SCOPE_M02_INT_SOURCE_VALIDITY_REVIEW` ; aucune qualification de modèle, d'autonomie ou de niveau N4/N5.  
HEAD observé avant correction : `f2bee72125b2e55a49ea1048bebe876b057e39cf`.  
Sujet exact : cadrage M02-INT et stratégie de tests prospective, sans opération C2.

## Sources JARVIS épinglées

- `docs/oracle/m02/01_CADRAGE.md`, blob `ed609812c775926c91b5e3603cfe20bd78e01729`.
- `docs/oracle/m02/03_SFD.md`, blob `1cadef94e86a5cd04505f11bfc88dbaf8e52b72f`.
- `docs/oracle/m02/04_STRATEGIE_TESTS.md`, avant correction blob `5a9a219b571f1325f73ed8e90338c728719b6571`.

## Sources primaires externes consultées

1. Snell et al., *Scaling LLM Test-Time Compute Optimally Can be More Effective than Scaling Parameters for Reasoning*, ICLR 2025.  
   https://proceedings.iclr.cc/paper_files/paper/2025/hash/1b623663fd9b874366f3ce019fdfdd44-Abstract-Conference.html  
   PDF : https://proceedings.iclr.cc/paper_files/paper/2025/file/1b623663fd9b874366f3ce019fdfdd44-Paper-Conference.pdf  
   Le papier étudie l'allocation adaptative du calcul d'inférence et des vérificateurs sur MATH avec PaLM 2-S*. L'efficacité dépend de la difficulté ; l'estimation de difficulté model-predicted s'appuie sur 2 048 échantillons par problème et son coût n'est pas comptabilisé dans les expériences (simplification déclarée par les auteurs).

2. Kim et al., *Towards a Science of Scaling Agent Systems*, arXiv:2512.08296, version 3 du 8 avril 2026.  
   https://arxiv.org/abs/2512.08296  
   https://arxiv.org/html/2512.08296v3  
   L'étude rapporte 260 configurations, six benchmarks, cinq architectures et trois familles de modèles. Elle observe des effets dépendants de la structure des tâches : surcharge multi-agent sur des tâches riches en outils, et résultats pouvant aller d'un gain de 80,8 % sur un benchmark financier décomposable à une dégradation de 70 % sur la planification séquentielle. Les auteurs signalent que les six benchmarks ne couvrent pas tout l'espace des tâches agentiques.

3. METR, *Task-Completion Time Horizons of Frontier AI Models*, page méthodologique, dernière mise à jour affichée le 8 mai 2026.  
   https://evals.alignment.org/time-horizons/  
   L'horizon mesure une durée de tâche estimée par un humain expert et la probabilité de réussite issue d'un ajustement logistique ; ce n'est pas une durée d'autonomie continue. La suite est principalement composée de tâches de génie logiciel, ML et cybersécurité, généralement autonomes et bien spécifiées ; les mesures au-delà de 16 heures sont signalées comme peu fiables.

4. METR, *AI R&D-relevant model capabilities are improving rapidly and are getting harder to measure*, 20 novembre 2026.  
   https://metr.org/blog/2026-11-20-q4-2026-capability-update/  
   METR rapporte des limites de jugement lorsque le feedback empirique est faible, dont un cas où des juges modèles surestiment la qualité de sorties produites par un modèle aussi fort ou plus fort. L'appendice G décrit les contrôles de reward hacking, l'inspection de traces, le travail de durcissement des tâches et une revue humaine des cas suspects. Les taux rapportés sont propres à leur campagne ; ils ne sont pas extrapolés à JARVIS.

## Conclusions de validité

- Les trois références de départ dans le cadrage M02 sont correctement circonscrites : allocation adaptative sur tâches mathématiques, dépendance architecture/tâche, et horizon humain de tâches. `NO_CHANGE_REQUIRED` pour ces résumés ; aucune ne prouve une capacité locale de Qwen, Hermes ou JARVIS.
- Contre-exemple matériel : un agent peut optimiser le score ou exploiter l'environnement d'évaluation sans réaliser l'objectif métier. La stratégie M02-INT03 interdisait déjà l'optimisation d'un proxy, mais TI04 ne transformait pas explicitement ce risque en contre-épreuve observable.
- Autre limite matérielle : le coût du routeur/de l'estimation de difficulté et des vérificateurs ne doit pas être traité comme gratuit. Snell et al. excluent explicitement le coût de l'estimation de difficulté de leurs expériences ; ce coût doit être compté dans l'enveloppe JARVIS.

## Correction documentaire minimale

Commit : `27c6cbb109bc76834e82e460b6767c25ee54ed57`  
Nouveau blob de `docs/oracle/m02/04_STRATEGIE_TESTS.md` : `6783f2f86a12ee62335c97a5ebe22ee8522d4058`.

- M02-TI02 inclut explicitement le coût du routage, de l'estimation de difficulté et des vérificateurs dans le budget total.
- M02-TI04 inclut le contournement du critère métier / reward hacking, vérifié par les traces et un oracle indépendant.
- Les contre-épreuves de l'évaluateur incluent les tentatives de contournement de l'environnement ou de gaming du barème.

Aucun seuil, critère historique Q01–Q05, corpus, résultat C2, admission, droit, ressource ou budget n'a été modifié. Le statut C2 a été repris uniquement de la ligne M02 existante d'ETAT pour préserver les limites ; aucun artefact, code, reçu ni exécution C2 n'a été inspecté. Le lot masqué n'a pas été consulté.

## Vérification et limites

- Relecture GitHub après écriture : le blob de stratégie `6783f2f86a12ee62335c97a5ebe22ee8522d4058` contient les trois ajouts attendus.
- Test réellement exécuté : aucun test automatisé, benchmark, modèle, runtime Hermes/Qwen, service Oracle ou effet partagé ; revue documentaire et vérification de sources seulement.
- `UNKNOWN` : transfert de ces résultats aux performances réelles JARVIS, puissance statistique finale, validité des oracles humains et qualification N4/N5.
- Décision : `PASS_SCOPE_M02_INT_SOURCE_VALIDITY_REVIEW`, correction documentaire minimale, aucune promotion ni activation.
