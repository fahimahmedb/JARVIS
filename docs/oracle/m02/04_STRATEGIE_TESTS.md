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
