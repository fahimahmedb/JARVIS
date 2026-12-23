# JARVIS en service sur Oracle ARM · 23 décembre 2026

Le premier chat JARVIS reliant Oracle, Mac et iPhone fonctionne avec Qwen 3.5 4B et le stockage natif d’Hermes. Le service tourne indépendamment de ChatGPT et de Dott. Le Mac accède au chat par tunnel SSH local et l’iPhone par HTTPS privé sur Tailscale.

Un client a soumis une question portant sur une note jointe, puis fermé la connexion. Qwen a répondu « Le carnet est turquoise [1]. » en 14,174 s. Un second client a retrouvé la réponse, la citation et le reçu complet. Le même identifiant de demande a été soumis à nouveau et le compteur est resté à une inférence. Le Mac a relu une réponse identique avant et après le redémarrage du service. Fahim a confirmé la lecture de la réponse et du reçu sur Safari iPhone. La demande de recette a été créée par le test HTTP sur Oracle.

[Reçu de l’inférence](receipt.json)

Les deux unités systemd utilisateur sont actives. Huit contrôles de régression sont passés sur ARM, dont la révocation, la déduplication, la reprise après interruption et le refus d’un mauvais domaine. Les protections J1 restent applicables.

Archive de livraison conservée dans le workspace, sur le Mac et sur Oracle. SHA-256 `865d27cadecadd7e8daf20b6bb7b395c4a8239819ba2bc38ce26a4359ec9f351`. Le profil initial a une fenêtre de sept jours, renouvelable. Les preuves ci-dessus portent sur le chat reconstruit. Les outils de projet et la qualification de l’agent Hermes complet restent ouverts.

## Qualification par jalon

| Jalon | Preuve acquise | Critère encore ouvert |
|---|---|---|
| M01 | Modèle et moteur vérifiés, inférence réelle, service ARM persistant | Frontière utile qualité–ressources, restauration et endurance |
| M02 | Qwen est consommé par le chat avec pièces et références | Corpus BA indépendant, comparaison et choix justifié du runtime |
| M03 | Conversation persistante, relecture après redémarrage, zéro renvoi pour le même identifiant | Ordonnanceur autonome de projets, baux et délégation en conditions réelles |
| M04 | Question sur une pièce jointe avec référence liée à la révision | Mission réelle JARVIS en lecture seule sur SHA exact et référence indépendante |
| M05 | Accès authentifié privé, relecture Mac et Safari iPhone, reçu complet | Mission de pilotage sur iPhone, STOP et reprise qualifiés en recette OWNER |
| M06 | Reçu primaire et tests de non-régression | Recette multi-projets, restauration, endurance 24 h, 7 j et 30 j, compétence sur tâches inédites |

Critères de sortie canoniques dans [ROADMAP.md](../../../ROADMAP.md). Préserver le budget de 0 EUR additionnel, la confidentialité et les limites d’autorité.

## Contrôles d’exploitation lancés le 23 décembre

- Restauration isolée sur l’instance ARM. Les deux bases SQLite sont passées à `integrity_check`. La copie a restitué trois tours terminés avec leurs reçus et est bloquée par STOP. Les sessions de la copie ont été supprimées. Les bases de l’instance active restent en service. Ce test ne couvre pas encore une perte d’hôte.
- Mesure d’endurance toutes les quinze minutes via un timer systemd utilisateur. Le premier relevé, à 00 h 26 UTC, confirme les deux unités actives et les deux sondes HTTP au vert, avec zéro redémarrage enregistré. Environ 7,54 Go pour Qwen et 44 Mo pour le chat à cet instant. La mesure ne lance aucune inférence et ne lit aucune conversation. Les échéances 24 h, 7 j et 30 j restent à observer.
- Scripts des deux contrôles dans [ops](ops). Arrêt du relevé avec `systemctl --user disable --now jarvis-qualification-sample.timer`.

La prochaine recette métier porte sur JARVIS en lecture seule à un SHA exact. Elle doit produire une décision vérifiable à partir de la roadmap, de l’état et de la preuve primaire, puis être comparée à une référence indépendante. Le passage au multi-projets et à l’écriture opérationnelle suit les critères de la roadmap.

## Plans existants à reprendre

- M01 reprend les mesures d’infrastructure du [pilote Oracle](../../../docs/oracle/M01_PILOTE.md) sur le service conversationnel déployé.
- M02 applique la [stratégie de qualification du raisonnement](../../../docs/oracle/m02/04_STRATEGIE_TESTS.md) au runtime et au modèle réels.
- M03 poursuit les [tests du superviseur](../../../docs/oracle/m03/04_STRATEGIE_TESTS.md) jusqu’au pilotage autonome d’un projet.
- M04 utilise le [pilote documentaire OWNER](../../../docs/oracle/m04/PILOTE_OWNER.md) et ses sources autorisées.
- M05 rapproche le chat déployé du [contrat de pilotage sur iPhone](../../../docs/lot-09/05_M05_IPHONE_CONTRAT.md).
- M06 s’appuie sur la [matrice de recette T01–T16 et F24](../../../docs/oracle/m06/RECETTE.md), puis les jalons d’endurance.

Premier essai en lecture seule sur le projet JARVIS, à partir de deux extraits gelés de la roadmap et de l’état publié au commit `2cafe9f`. Qwen identifie correctement la recette OWNER et les trois échéances d’endurance encore ouvertes, avec les deux références, en 29,306 s. La formulation « non-respect des délais » est imprécise. Les échéances sont en cours d’observation. Ce premier essai utilise des extraits fournis au chat. La sélection autonome des sources et la revue indépendante restent à qualifier. [Reçu du cas](roadmap-case.json)

## Revue des jalons depuis le chat · 23 décembre

Le sélecteur M01 à M06 ajoute la commande `/jalon M05` ou son équivalent au texte de la demande. Le service charge les lignes correspondantes de ROADMAP.md et du présent bilan à la révision Git `0ce20a7d6bd8dbca76aa5f990f3fb2441409b0e7`. Cette vue hors ligne est figée. Pour l’actualiser, revoir la révision dans deploy/conversation/freeze_roadmap.py, régénérer les deux fichiers, tester et déployer l’ensemble.

Sur Oracle, le [cas M05](m05-review.json) a consommé les deux extraits en 53,866 secondes. Le modèle a identifié le besoin de recette STOP et reprise. Son affirmation sur l’absence de preuve iPhone contredit le constat de Fahim. La décision de clôture reste ouverte. Le chat présente maintenant les acquis et critères ouverts directement depuis les extraits vérifiés, au-dessus de l’avis du modèle. Après redémarrage, la relecture authentifiée du même tour a retrouvé la réponse d’origine et la référence exacte avec une seule tentative.

Onze tests sur ARM ont réussi. Deux clients Chromium, dont un de 390 pixels, ont vérifié le sélecteur, la réponse, le reçu et la révocation avec un modèle contrôlé. La nouvelle commande reste à qualifier en usage physique sur Safari. Le test du prompt révisé sur une nouvelle mission et l’évaluation indépendante restent ouverts.
