# Roadmap BA — lots et critères de sortie
L'avancement courant est uniquement dans [ETAT.md](ETAT.md). Les six jalons gardent leurs critères. Côté développement, six rôles permanents sont confiés un pour un à six sous-agents internes du Dot qui travaillent en parallèle sur GitHub dans leurs mandats distincts ; voir [le registre des rôles](roles/README.md). Côté produit, ni les six agents de développement ni leur configuration ne démontrent l'autonomie sans ChatGPT. Priorité au développement fonctionnel et aux essais réels réversibles ; les critères de sortie sont des objectifs de qualification, pas des formalités à répéter avant chaque action. Respecter les dépendances matérielles, permissions et protections.

| ID | Capacité | Dépendances | Critère de sortie | Extension réutilisable |
|---|---|---|---|---|
| L00 | Gouvernance et mémoire de développement | — | mandat, rôles, skills, état, preuves et dépôt privé vérifiés | F01 : profils canoniques |
| L01 | Socle transactionnel | L00 pour livraison formelle | file, baux, preuves, STOP, récupération et démonstration CLI synthétique | F02 : file native, reprise/idempotence |
| L02 | Autonomie permanente | L01 | ordonnanceur borné, continuation sans client, crash/reprise, idle honnête, arrêt vérifié | F02,F18,F19,F27 : réveils, veille et automatisation sans IA |
| L03 | Moteur IA | L01, L11 pour accès externe | adapter local interchangeable, sorties contrôlées, benchmark utile, quotas fail-closed ; API optionnelle | F04,F05 : modèles locaux, option distante non admise |
| L04 | Mémoire des projets | L01 | lecture et réconciliation canonique par SHA, pas de deuxième canon, permissions vérifiées | F01,F16,F17 : mémoire canonique et recherche locale |
| L05 | Superviseur intelligent | L02–L04 | choisit une prochaine action admissible, challenge et preuves, abstention, évaluation sur corpus tenu à part | F03,F10,F29 : supervision utile, preuve et skills |
| L06 | Outils opérationnels | L01, L11 pour chaque outil | adaptateurs terminal/Git/web/fichiers, permissions minimales, preuve et refus ; navigateur si utile | F06–F15,F18,F19,F27 : recherche, navigateur, documents, code, données et MCP |
| L07 | Délégation multi-agents | L02–L06 | rôles, baux, isolement, absence de doublons, revue indépendante prouvée ou UNKNOWN | F02,F03 : délégation et revue native |
| L08 | Intégration projets réels | L04–L07, sécurité L11 | un projet en lecture seule puis écritures strictement autorisées ; recette projet par projet | F11–F15,F28 : projets réels et intégrations autorisées |
| L09 | Interface iPhone | L02, L05, L11 | authentification, état, objectifs, STOP et reçus accessibles sans exposer de service public | F20–F22 : webapp, alertes et voix |
| L10 | Amélioration continue | L05–L08 | apprentissage versionné avec corpus séparé et mesure du gain, rollback, pas d'auto-modification de politique | F16,F17,F29 : amélioration mesurée |
| L11 | Sécurité, coûts et confidentialité | transverse L00–L10 | permission réelle, isolation OS, injection, quota zéro, egress, récupération, pas de fuite ; condition de promotion, pas un chantier reporté | F05,F14,F23–F26 : droits, coût, isolation, sauvegarde et supply-chain |
| L12 | Déploiement Oracle et recette | lots requis, inventaire Oracle, L11 | preuve déploiement exact, tests T01–T16 complets, endurance 24h/7j/30j, mobile, reprise, recette OWNER | F24,F25,F30 : déploiement, reprise et endurance |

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

Le benchmark GPT-OSS déjà gelé reste une preuve historique de transport/décision bornée, pas le gate de sélection du cerveau. M03 spécifique GPT-OSS est PARK ; ne pas installer les unités historiques. Source de recherche et correspondance des lots : docs/oracle/reuse/REUSE.md. Réutiliser L01 pour les contrôles de preuve qui restent utiles ; pas de deuxième file d'orchestration. Mac renfort facultatif selon décision OWNER, sans dépendance de continuité. Modèles distants gratuits facultatifs, non admis par défaut. Ne pas recommencer les lots synthétiques inchangés.

## Extension de fonctionnalités réutilisables — 0 EUR
Les 30 exigences F01–F30 dans [CAPABILITES.md](docs/oracle/reuse/CAPABILITES.md) enrichissent les lots ci-dessus, sans nouveau registre ni nouveau lot. Les 62 identités candidates et les 185 skills natifs sont inventoriés en preuves, 14 répertoires upstream récupérés, huit profils natifs générables.
P0 d'abord, P1/P2 à la demande : un runtime principal et un modèle actif, pas d'empilement permanent de services. Le catalogue est une liste de réutilisation/admission, pas une déclaration de 30 fonctions livrées. Logiciels locaux sans quota commercial de requêtes ; ressources physiques et conditions de service restent des limites.

Les API gratuites, la voix et l'automatisation navigateur ne sont pas des dépendances obligatoires du premier produit utile. Une alternative mieux prouvée peut remplacer une brique par ADR. Aucun nombre de lots clos ne représente à lui seul le pourcentage d'achèvement.

## Extension prospective OWNER — critères intellectuels INT01–INT07
S'ajoute aux gates historiques sans reclasser leurs résultats, déplacer leurs seuils ni créer de lot. Un socle utile peut être livré sans label senior ; activation d'une capacité et revendication intellectuelle nécessitent leurs preuves propres.
| Jalon | Responsabilité | Qualification additionnelle |
|---|---|---|
| M01 | Calcul utile et contexte | M01-CU01–07/T-CU01–09 ; frontière mesurée qualité/ressources, stabilité hôte et restauration sur ARM dédié, mission entière. |
| M02 | Raisonnement et jugement | M02-INT01–08/TI01–08 ; référentiel commun, A–F, cas ouverts, correction externe, référence crédible et coût humain total. |
| M03 | Direction stratégique | S01–S10/T1–T11 ; arbitrages, risques, trajectoires, comparaison directe/fixe/adaptative. |
| M04 | Intelligence appliquée | IA01–07 et trajectoires inédites, référence humaine, aveugle, valeur réelle et charge humaine. |
| M05 | Pilotage et synthèse | R13–R20/C14–C23 ; compréhension, confiance, proactivité utile et preuve iPhone réel. |
| M06 | Expertise et transfert | I7.a–h/R8 ; gain sur familles nouvelles, non-régression, restauration, compétence par domaine. |
Référentiel M02 unique ; pas de deuxième canon ni de qualification par moyenne globale. Réouvrir seulement phases affectées. Contributions documentaires sources : M01 12c38415504b9bfa1018f42bae8214d7325c195c ; M03 55d35a96da4adf099798b592f81021979e121e7f ; M04 24664ddac8b75147b000fb2c112eae983621acc5 ; M05 51d2c1cf5100dbd3d5f97605ee07e49e9de4398a ; guide 7e18debfa7039f79b116c6c1c6a3ed31bd63ea34 ; M06 651cd786fc51eab067c52ca26504507c176e090a. Revue indépendante et tests runtime dus. ETAT seul état opérationnel.

## Décision OWNER — ressources dédiées et distribuées (13 décembre 2026, 17:14 CET)
L'ARM quant-p0-targer (2 OCPU, MemTotal mesuré 12211460 Kio) est désormais réservé à JARVIS. La coexistence Quant-Trade sur cette instance et les plafonds imposés uniquement à ce titre sont caducs. Intervention unique M01/M02 : M01 a arrêté/désactivé les deux unités Quant actives (reçu dans ETAT.md) ; ne pas rejouer ni réactiver Quant sans nouvelle décision OWNER. Données, historique, dépôt et possibilité de restauration préservés. Les autres accès Quant restent interdits. Les limites de sécurité, droits, STOP, coût additionnel 0 EUR et INT01–INT07 demeurent ; réserver le minimum OS démontré et mesurer la stabilité sous charge. Ne pas confondre décision d'allocation et qualification effective.
Ressources existantes annoncées par OWNER : quant-worker-01/02 Oracle AMD 1 Go chacun, WORKER_TEST_PASS antérieur déclaré ; MacBook Air facultatif 8 Go et 4 CPU logiques. Ne pas recréer ni redimensionner. ARM prioritaire pour une inférence à la fois ; workers pour tâches indépendantes légères, orchestration, documents, vérification, préparation et surveillance selon permissions et capacité prouvées. Mac facultatif, jamais requis pour continuité Oracle. Réutiliser ordonnanceur natif unique ; communications, identités minimales, ressources, déconnexion/reprise et non-double-effet à qualifier, sans nouvelle exposition ni dépendance payante. Les ressources complémentaires ne sont pas déclarées accessibles/qualifiées avant preuves actuelles. Les anciens plafonds, interdictions de bascule et critères de coexistence Quant sur ARM sont historiques ; les preuves et autres critères techniques/scientifiques restent intacts.
