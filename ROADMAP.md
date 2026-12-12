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

## Ordonnancement Oracle-first — jalons transverses (ADR-0004)
Les 13 lots restent inchangés. CONNECT un runtime agentique existant avant de construire ses équivalents. Le choix n'est pas lié au GPT-OSS de Quant-Trade.

| Jalon | Besoin et lots | Critère de passage |
|---|---|---|
| M01 | Infrastructure et transport Oracle (L03/L12) | compatibilité ARM, identité modèle et transport ; résultat GPT-OSS = canari uniquement |
| M02 | Sélection runtime + modèle (L03/L05/L07/L10) | Hermes candidat principal, NanoBot challenger ; capacité réelle, contexte, coût, corpus BA avec outils et témoin, verdict sur couple |
| M03 | Autonomie sans chat, ressources dédiées (L01/L02/L11/L12) | orchestrateur natif retenu, file unique, code/état séparés, droits, reprise, STOP et bascule réversible |
| M04 | Premier vrai projet utile (L04/L05/L06/L07/L08/L11) | JARVIS lecture seule, SHA exact, mission réelle et preuve indépendante, aucune mutation non autorisée |
| M05 | Pilotage depuis iPhone (L09/L11/L12) | réutiliser Webapp native si qualifiée, tunnel privé/auth, suivi et STOP/reprise, test iPhone |
| M06 | Extension multi-projets et recette (L06–L12) | intégrations au cas par cas, amélioration utile, restauration/endurance et recette OWNER |

Le benchmark GPT-OSS déjà gelé reste une preuve historique de transport/décision bornée, pas le gate de sélection du cerveau. M03 spécifique GPT-OSS est PARK ; ne pas installer les unités historiques. Source de recherche et correspondance des lots : docs/oracle/reuse/REUSE.md. Réutiliser L01 pour les contrôles de preuve qui restent utiles ; pas de deuxième file d'orchestration. Mac administration/transfert seulement. Modèles distants gratuits facultatifs, non admis par défaut. Ne pas recommencer les lots synthétiques inchangés.

Les API gratuites, la voix et l'automatisation navigateur ne sont pas des dépendances obligatoires du premier produit utile. Une alternative mieux prouvée peut remplacer une brique par ADR. Aucun nombre de lots clos ne représente à lui seul le pourcentage d'achèvement.
