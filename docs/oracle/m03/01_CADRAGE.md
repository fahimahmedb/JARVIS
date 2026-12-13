# M03 — autonomie Oracle, canari avant bascule

> **Mode de développement actif — décision OWNER 2026-12-13 :** le chat responsable de ce jalon agit directement, sans coordinateur, assistant, attribution ni réception intermédiaire. Les anciennes mentions organisationnelles et étapes de passation ci-dessous sont historiques, non bloquantes. Les critères de qualification du produit restent des critères de résultat, pas des préconditions à chaque essai DEV autorisé. Appliquer le MANDAT et AGENTS actuels ; avancer sur les actions réversibles possibles, même si une dépendance finale reste ouverte.

> **Historique GPT-OSS — PARK (ADR-0004).** Texte conservé ci-dessous à l'identique ; les commandes, paramètres et choix d'architecture historiques ne sont pas applicables au runtime natif ni autorisés à l'exécution. En cas de conflit, appliquer le périmètre natif et la spécification stratégique en fin de ce document, sous réserve d'admission.

L01/L02/L03/L11/L12. Reuse du service modèle existant et du pattern systemd de Quant-Trade (runbook historique blob 5b00ba9955deb35716c0f3447e8f2a830db84a36). Une unité JARVIS, un timer, un utilisateur système dédié, un seul cycle par réveil. Pas de deuxième ordonnanceur, pas de réinstallation. M01 doit avoir livré les preuves réelles, M02 doit avoir qualifié la voie IA avant activation ; sinon corriger le défaut précis.
M03A : canari synthétique Oracle, aucune permission réelle GitHub ni d'autres projets. M04 rendra le service utile sur JARVIS en lecture seule. Pas de suppression du volume Quant-Trade. Basculer le timer Quant uniquement après preuve et possibilité de restauration.

## Cadrage complémentaire — direction de projets et orchestration adaptative

Source OWNER 2026-12-13, extension M03 puis ordre d'inscription durable 03h49. [ADR-0005, delta stratégique initial](https://github.com/fahimahmedb/JARVIS/blob/29c41534a5ea14fca32c7ec300f93039b9fef609/decisions/ADR-0005.md). Statut de cette révision : spécification M03 versionnée sur branche, PREPARATION_ONLY, revue indépendante et intégration main non acquises. Aucun droit de déploiement.

Objectif : convertir le raisonnement qualifié M02 en progression organisationnelle utile, mesurée et vérifiée, indépendante d'un chat. M03 porte la supervision stratégique, l'arbitrage inter-projets, le routage adaptatif, le budget intellectuel et la continuation durable en plus de l'autonomie native. Rattachements transverses proposés L05/L07, sans reprendre leurs artefacts ni créer de lot. M04/M06 gardent validation réelle et endurance. Pilote uniquement synthétique ; un runtime et une inférence active au départ, Oracle-first, 0 EUR.

M02 réel (couple runtime/modèle, C2/proof et contrat gelé) est prérequis d'activation ; BLOCK_REAL_M02 maintenu tant que la qualification réelle n'est pas prouvée. Aucune dépense ou effet Quant. [ADR-0004](../../../decisions/ADR-0004.md) et [ADR-0005](../../../decisions/ADR-0005.md) gouvernent le choix natif ; la SFD GPT-OSS historique reste PARK. Pas de deuxième ordonnanceur, file, base ou canon. Les critères H01–H06 restent une référence et ne sont ni abrogés ni réputés réussis par ce delta.

Livrables du jalon : [besoins H01–H06 et S01–S07](02_BESOINS.md), [SFD native et stratégique](03_SFD.md), [stratégie de recette et matrice](04_STRATEGIE_TESTS.md). La sortie M03 exige les gates de vie native déjà définis et la qualification organisationnelle supplémentaire ; une CI, un scheduler fonctionnel ou un PASS M02 ne suffisent pas. Aucun critère antérieur n'est effacé ; le mapping historique/natif reste conditionnel.

## Passation transverse au Coordinateur — instruction OWNER 03h49

Le présent bloc est une demande de consolidation, non une mutation des autres autorités. Le Coordinateur réceptionne les SHA de livraison et sollicite un reviewer distinct ; il consolide ETAT et prépare l'intégration selon les permissions. OWNER seul modifie MANDAT ou autorise sa modification dans le cadre prévu. Ne pas traiter une branche comme main.

| Surface canonique | Delta à répercuter / contrôle demandé | Responsable |
|---|---|---|
| MANDAT.md — Finalité / critères produit | Direction de projets senior : objectif, chemin critique, arbitrage et replanification, orchestration adaptative, budget et preuve de valeur vérifiée ; aucune extension d'autorité ni autonomie de politique. | OWNER ; coordinateur transmet le delta |
| ROADMAP.md — M03 | Ajouter séniorité stratégique et critères S01–S07 / T1–T8, comparaison fixe/adaptative/directe à ressources comparables ; préserver gate M02, STOP/reprise, file native et rattachements L05/L07 sans déplacer les responsabilités. | Coordinateur |
| AGENTS.md / méthode BA existante | Choix du mode le plus simple admissible, valeur marginale, budgets cumulatifs, non-indépendance de mêmes poids, replanification et critères gelés avant observation ; pas de deuxième registre. | Coordinateur, avec BA/QA compétents |
| Instructions communes du Projet JARVIS dans ChatGPT | Reporter les mêmes principes de travail dans les instructions existantes (pas nouvelle mémoire) et pointer vers les artefacts canoniques après intégration ; distinguer règles de développement Chat et capacités runtime. Vérifier la version effectivement modifiée par OWNER/gestionnaire autorisé. | Coordinateur transmet à OWNER/gestionnaire du Projet |
| ETAT.md | Consigner seulement livraison branche, SHA/PR, revue, intégration effective ou BLOCK/UNKNOWN et prochain geste ; ne pas annoncer une qualification. | Coordinateur seul |

Texte de transmission à reprendre dans les instructions communes existantes, après arbitrage : « Piloter par objectifs et valeur marginale ; relire le canon, identifier le chemin critique et les dépendances, réviser le plan après événement matériel ; choisir le mode le plus simple admissible, déléguer/revoir uniquement lorsque le gain le justifie, ne pas confondre rôles et indépendance ; borner le budget cumulé, conserver preuves et checkpoint, poursuivre sans relance les actions admissibles, arrêter sur objectif prouvé, limite réelle ou absence de valeur. Les règles et critères M03 versionnés font référence ; aucune permission, activation ou contournement implicite. » Ce texte est un delta à appliquer par l'autorité compétente, pas une seconde version normative du mandat.

Réception et modification des instructions ChatGPT : UNKNOWN jusqu'à preuve de l'autorité compétente ; aucune modification effectuée par M03. Un lien exact au commit de livraison devra être consigné par le Coordinateur dans ETAT après réception ; ne pas modifier ETAT dans ce lot.

## Extension INT01/02/04
But : diriger des objectifs évolutifs, arbitrer valeur, capacité et échéances, anticiper conséquences aval et réduire charge de direction OWNER. Production de tâches et fonctionnement H24 ne sont pas des objectifs intellectuels. Conserver architecture native unique, gate M02 et distinction historique PARK.
