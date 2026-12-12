# Roadmap BA — lots et critères de sortie
L'avancement courant est uniquement dans ETAT.md. Chaque lot applique le cycle de MANDAT.md. Ordre par dépendances, sécurité transverse dès L00 ; les lots réversibles peuvent être qualifiés indépendamment sans contourner les critères.

| ID | Capacité | Dépendances | Critère de sortie |
|---|---|---|---|
| L00 | Gouvernance et mémoire de développement | — | mandat, rôles, skills, état, preuves et dépôt privé vérifiés |
| L01 | Socle transactionnel | L00 pour livraison formelle | file, baux, preuves, STOP, récupération et démonstration CLI synthétique |
| L02 | Autonomie permanente | L01 | ordonnanceur borné, continuation sans client, crash/reprise, idle honnête, arrêt vérifié |
| L03 | Moteur IA | L01, L11 pour accès externe | adapter local interchangeable, sorties contrôlées, benchmark utile, quotas fail-closed ; API optionnelle |
| L04 | Mémoire des projets | L01 | lecture et réconciliation canonique par SHA, pas de deuxième canon, permissions vérifiées |
| L05 | Superviseur intelligent | L02–L04 | choisit une prochaine action admissible, challenge et preuves, abstention, évaluation sur corpus tenu à part |
| L06 | Outils opérationnels | L01, L11 pour chaque outil | adaptateurs terminal/Git/web/fichiers, permissions minimales, preuve et refus ; navigateur si utile |
| L07 | Délégation multi-agents | L02–L06 | rôles, baux, isolement, absence de doublons, revue indépendante prouvée ou UNKNOWN |
| L08 | Intégration projets réels | L04–L07, sécurité L11 | un projet en lecture seule puis écritures strictement autorisées ; recette projet par projet |
| L09 | Interface iPhone | L02, L05, L11 | authentification, état, objectifs, STOP et reçus accessibles sans exposer de service public |
| L10 | Amélioration continue | L05–L08 | apprentissage versionné avec corpus séparé et mesure du gain, rollback, pas d'auto-modification de politique |
| L11 | Sécurité, coûts et confidentialité | transverse L00–L10 | permission réelle, isolation OS, injection, quota zéro, egress, récupération, pas de fuite ; condition de promotion, pas un chantier reporté |
| L12 | Déploiement Oracle et recette | lots requis, inventaire Oracle, L11 | preuve déploiement exact, tests T01–T16 complets, endurance 24h/7j/30j, mobile, reprise, recette OWNER |

Les API gratuites, la voix et l'automatisation navigateur ne sont pas des dépendances obligatoires du premier produit utile. Une alternative mieux prouvée peut remplacer une brique par ADR. Aucun nombre de lots clos ne représente à lui seul le pourcentage d'achèvement.
