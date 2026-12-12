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

## Ordonnancement Oracle-first — jalons transverses
Les jalons ci-dessous ne remplacent ni les 13 lots ni ETAT.md. Chaque sortie exige une preuve, et la branche de réparation minimale si échec. Le lot L12 n'est plus un chantier reporté à la fin : l'environnement cible est qualifié progressivement dès M01.

| Jalon | Besoin utilisateur et lots | Critère de passage |
|---|---|---|
| M01 | Modèle existant accessible à JARVIS sur Oracle (L03/L12) | identité, poids, régression ARM, inférence réelle et reçu E2E, timer Quant rétabli |
| M02 | Choisir le travail réellement utile, s'abstenir si aucun (L03/L05/L10) | corpus gelé distinct, témoin, score utile, refus, latence ; aucune promotion si échec |
| M03 | Autonomie sans chat, ressources dédiées (L01/L02/L11/L12) | service système dédié, code immuable/état séparé, droits effectifs, reprise, STOP, bascule réversible du timer Quant |
| M04 | Premier vrai projet utile en lecture seule (L04/L05/L06/L07/L08/L11) | GitHub lecture seule et SHA exact, une mission du projet JARVIS lui-même, preuve indépendante du modèle, aucun effet externe non autorisé |
| M05 | Pilotage depuis iPhone (L09/L11/L12) | tunnel privé/authentification, lecture et STOP/reprise, test sur iPhone réel |
| M06 | Extension multi-projets, outils, amélioration (L06–L12) | intégrations au cas par cas, évaluation utile, restauration/endurance 24h/7j/30j, recette OWNER |

M03 peut être préparé sans M02 mais son activation avec le modèle réel exige un verdict approprié M01/M02 et les gates OS. L08 ne consiste pas à laisser JARVIS écrire indistinctement dans tous les dépôts. La première intégration est en lecture seule du dépôt JARVIS, sans Quant-Trade, Embauche ou Relais 27 ; les permissions sont ajoutées ensuite selon bénéfice et preuve.
Le Mac reste un poste de transfert et d'administration, pas un environnement d'inférence de remplacement. Ne pas réouvrir les lots synthétiques pour multiplier les tests sans effet sur ces gates.

Les API gratuites, la voix et l'automatisation navigateur ne sont pas des dépendances obligatoires du premier produit utile. Une alternative mieux prouvée peut remplacer une brique par ADR. Aucun nombre de lots clos ne représente à lui seul le pourcentage d'achèvement.
