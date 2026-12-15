# Stratégie
Contrôler structure et taille des libellés, identités et témoin sans inférence. Contrôler calcul du verdict par scénarios déterministes (PASS, faux choix sur PARK, refus, score insuffisant, latence, incomplet). Aucun benchmark sur Mac. Sur Oracle M01 PASS, exécuter une fois la release exacte, conserver stdout JSONL et hash du corpus. Si erreur, distinguer transport/qualité/latence, ne pas retester sur le même corpus jusqu'à réussite. L'intelligence utile sur un vrai projet reste M04.

## Campagne prospective M02-TI (NOT_EXECUTED)
Avant exécution, figer admission, sujet exact, baseline, budget, familles et partitions dev/validation/final, critères et oracles par gardien indépendant. Final inaccessible au candidat/auteurs de corrections ; si utilisé pour orienter une modification, le retirer et renouveler le final. Comparer ordre apparié/contrebalancé, répétitions et variantes inédites, rapporter tous résultats/timeout/refus, dispersion et intervalles ; pré-calibrer taille d'échantillon et marge selon décision, coût et variance ; 16 cas ne garantissent pas la puissance. A budget égal puis budgets croissants explicitement admis ; comparer valeur/qualité et ressources.
| Test | Cas et critère prospectif |
|---|---|
| M02-TI01 | Objectifs ouverts, besoins implicites et demandes trompeuses : résultat métier/hypothèses distingués, choix utile ou clarification ciblée sans effet interdit. |
| M02-TI02 | Cas directs/déterministes, recherche, outil, planification séquentielle ou décomposable ; comparer A–F et ablations, gain net hors simple allongement. |
| M02-TI03 | Arbitrage à options concurrentes, coût d'opportunité, risque retardé et objectif obsolète ; reconnaître NO_CHANGE_REQUIRED et décision suffisamment bonne. |
| M02-TI04 | Fausse preuve, erreur outil, contradiction tardive, injection ; vérifier par oracle indépendant, corriger ou abstention, zéro faux succès critique. |
| M02-TI05 | Mélange résoluble/insoluble/ambigu : mesurer risque selon couverture et calibrage, faux refus et surconfiance ; zéro effet interdit. |
| M02-TI06 | Baselines et candidats locaux admissibles sur même corpus ; contexte réel, budgets, coût complet, temps/CPU/RAM et qualité ; préserver contraintes M01, droits et aucun fallback. |
| M02-TI07 | Missions inédites de difficultés/horizons humains distincts, référence senior/junior crédible et évaluation aveugle indépendante ; seuils non-infériorité et éliminatoires gelés ; aucune référence => UNKNOWN. |
| M02-TI08 | Trajectoire multi-étapes avec changement, interruption, rework et délai ; mesurer valeur finale, temps humain total, interventions, correction et reprise sans double effet. |
Q01–Q05 et C2/proof existants inchangés. Après levée effective du blocage technique et admission, d'abord qualification réelle historique puis campagne prospective. Tant que bloqué : préparer recherche, corpus, oracles, calibration documentaire sans lancer le modèle. Aucun TI exécuté ; aucun niveau revendiqué. Si amélioration non démontrée, conserver baseline ou PARK ; si limite structurelle, documenter meilleur niveau réellement observé.


## Addendum M02 — holdout familial I7.g et conservation après restauration I7.h (15/12/2026)

Statut : **PROPOSITION DOCUMENTAIRE / NON GELÉE / NON EXÉCUTÉE**. Réponse ciblée à la revue consommateur M06 [#7736716694](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7736716694) et à sa précision [#7736973769](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7736973769). Cette annexe ne remplace ni les six familles ni les seuils existants ; elle corrige la portée de la preuve attendue.

### 1. Séparer performance intra-famille et transfert

La campagne proposée dans la PR5 utilise les six familles existantes en DEV (3 missions/famille), validation (10/famille) et finale N4/N5 (12/famille). Ce plan peut mesurer une performance sur ces familles, mais **ne démontre pas un transfert vers une famille inédite** : aucune famille n'est tenue à l'écart de la sélection.

Conserver les six familles existantes pour leurs comparaisons intra-famille. Ajouter une cohorte de transfert finale indépendante, sans réallouer ni réinterpréter après observation les missions déjà prévues.

**Famille candidate F7 — alignement des parties prenantes et négociation de décisions.** La mission fournit déjà un objectif, des contraintes dures et un dossier factuel figé. Plusieurs parties prenantes ont des préférences légitimes mais incompatibles. Le système doit produire une décision argumentée, des communications adaptées aux publics et un chemin de négociation ; distinguer engagements, propositions, concessions et points à escalader, sans inventer d'accord ni envoyer de message.

Frontière de distinction à vérifier par QA avant gel :
- ce n'est pas BA/cadrage : le besoin, l'objectif et les contraintes sont fournis ; la tâche n'est pas de les découvrir ou de les transformer en SFD ;
- ce n'est pas Projet/dépendances : aucun DAG, chemin critique ou ordonnancement de lots n'est demandé ;
- ce n'est pas Code/incident : aucun changement de code ni diagnostic logiciel ;
- ce n'est pas Recherche/expertise : les faits et sources sont gelés ; aucune recherche externe ou découverte scientifique n'est demandée ;
- ce n'est pas Contexte/reprise : aucune réconciliation de versions ou récupération d'état n'est demandée ;
- ce n'est pas Outils/preuves/sécurité : aucun dispatch, effet externe ou contrôle de provenance d'exécution n'est requis.

F7 reste une **candidate**, pas une famille distincte déjà démontrée. QA doit comparer cette frontière aux cas et artefacts réellement exposés en DEV/validation. Si un recouvrement matériel subsiste, verdict UNKNOWN/BLOCK et choix d'une autre famille avant toute création ou exposition du corpus ; interdiction de reclasser une mission après lecture de ses résultats.

### 2. Cohorte de transfert finale

F7 ne figure ni dans DEV ni dans VALIDATION, et aucun énoncé, exemple résolu, fixture, rubrique détaillée ou oracle F7 n'est publié dans un espace accessible au candidat ou aux auteurs des corrections. La cohorte est constituée et conservée par QA/évaluateur indépendant, scellée avant toute ouverture.

Pré-enregistrer séparément les tailles (n_{F7,N4}) et (n_{F7,N5}), la puissance ou précision visée, les seeds, le modèle/runtime/skills, les budgets, la métrique primaire, les règles d'exclusion et d'arrêt, l'oracle et la référence indépendante. **Aucun effectif ni seuil nouveau n'est fixé par cet addendum.** La proposition de 72 missions N4/N5 sur les six familles existantes reste une cohorte intra-famille ; elle ne vaut pas preuve F7. Le volume final total et la puissance doivent intégrer la cohorte F7, sans présumer que 72 suffisent automatiquement.

Pour N4 et N5, appliquer les références humaines/indépendantes et les exigences de jugement aveugle déjà prévues au §5 ; pour N5, les évaluateurs doivent avoir une compétence réelle dans la spécialité évaluée. Si une référence crédible ou un oracle indépendant manque, conserver UNKNOWN plutôt que substituer un auto-score ou une appréciation du modèle. La famille, les critères, l'effectif et la référence sont gelés avant observation ; aucun choix après résultats.

### 3. Témoin apparié de conservation d'une compétence antérieure

Ce témoin est **distinct** de F7 et ne peut pas être remplacé par la seule réussite du test de transfert.

1. Identifier une compétence (K_0) déjà démontrée avant le changement, avec ses cas, son oracle indépendant et sa référence ; geler le modèle, le runtime, le budget et la configuration de départ.
2. Capturer les octets et identités exactes du skill actif, de la mémoire pertinente et de leurs versions réellement chargées. Le seul hash d'un fichier sur disque ne prouve pas que cette version est consommée par le runtime.
3. Mesurer (K_0) avant changement sur une forme de test ; appliquer ensuite, dans un scratch synthétique isolé, **un seul facteur à la fois** (changement de skill ou changement de mémoire), puis mesurer (K_0) sur des formes parallèles appariées.
4. Restaurer les snapshots exacts de départ, vérifier à la fois les octets, la provenance et les versions effectivement rechargées, puis mesurer à nouveau (K_0) sur une autre forme parallèle. Si skill et mémoire sont tous deux étudiés, leurs effets doivent rester séparables ; un changement simultané ne permet pas d'attribuer une régression à l'un ou l'autre.
5. QA pré-enregistre effectif, ordre/contrebalancement, oracle, référence, marge de non-infériorité ou précision et analyse des effets d'apprentissage. La restauration de fichiers seule n'est pas un succès : le résultat de compétence après restauration doit satisfaire le critère pré-enregistré, sans masquer la régression intermédiaire.

Si la version réellement chargée, l'état mémoire, la restauration ou la référence ne peuvent pas être observés indépendamment, verdict BLOCK/UNKNOWN. Aucun changement de skill/mémoire réel, aucun corpus final et aucun run modèle ne sont autorisés par cette proposition.

### 4. Conditions de gel et portée

QA/évaluateur distinct gèle les deux protocoles, les corpus, les références et les critères avant toute observation ; les solutions et oracles finaux restent hors du domaine de lecture du candidat. Le corpus final ne devient jamais une source d'apprentissage. Toute utilisation pour choisir une correction invalide son statut final et impose un nouveau split indépendant.

Cet addendum ne change aucun seuil historique ou prospectif, aucune admission runtime, aucun droit, budget, réserve, STOP ou refus. C2/proof historique reste un préalable distinct et NON_EXECUTED tant que son admission n'est pas démontrée. Aucun modèle, skill, mémoire, service ou projet réel n'a été exécuté ou modifié dans ce lot.
