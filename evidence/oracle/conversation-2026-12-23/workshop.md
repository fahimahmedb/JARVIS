# Atelier V1 · Une règle proposée, évaluée, activée et relue sur Oracle ARM

Le 23 décembre 2026, une demande de bilan M05 a produit la même réponse en préproduction, dans le chat de recette et à la relecture depuis le Mac. La règle distingue désormais l’accès déjà constaté sur iPhone du STOP et de la reprise à vérifier. Le [reçu technique](workshop.json) contient le plan JSON exact, les mesures et les empreintes des deux essais. Aucun contenu de conversation privée ne fait partie du jeu d’évaluation.

## Utilisation

Dans le chat privé actualisé, envoyer `/jalon M05` ou choisir M05 et envoyer le texte prérempli. Le bilan fonctionne aussi pour M01 à M06. Le reçu indique la compétence, sa version, ses sources et le nombre d’appels au modèle. Une question libre conserve la génération par Qwen. Chaque demande `/jalon` se fonde sur les pièces gelées sans contexte des échanges précédents.

**Atelier** affiche les essais et l’aperçu M05. Choisir « Prochaine action » ou « Critères et preuves », puis « Proposer et tester ». Par défaut, le propriétaire décide après les tests. La case d’activation automatique vaut pour ce seul essai. Après activation, « Essayer sur M05 » prépare la commande. « Retour arrière » retire la règle et rétablit le traitement libre antérieur. Les anciennes réponses et leurs reçus restent inchangés.

## Mesure et interprétation

| Observation sur M05 | Préproduction | Recette active |
|---|---:|---:|
| Proposition Qwen et qualification complète | 54,452 s | 44,730 s |
| Durée de la génération de référence incluse ci-dessus | 46,119 s | 36,465 s |
| Champs Git repris textuellement par la référence | 0/2 | 0/2 |
| Champs repris par le bilan activé | 2/2 | 2/2 |
| Traitement du nouveau bilan côté serveur | 24 ms | 34 ms |
| Appels au modèle pour ce bilan | 0 | 0 |

La référence mesure une génération et le nouveau bilan une composition déterministe. Les durées excluent l’affichage et le réseau. La copie exacte mesure la fidélité textuelle, sans attribuer de note sémantique aux paraphrases. Le gain vient du programme qui restitue les sources. Qwen a choisi l’ordre des rubriques et le verbe dans une liste fermée. Ses poids sont inchangés. Chaque essai d’amélioration réussi utilise deux inférences. Le seul cas réel comparé est M05.

Les deux propositions indépendantes ont produit le même JSON et la même empreinte sur six aperçus. Les commits locaux diffèrent car chaque essai a son propre identifiant. Le rapport enregistre le passage en service avant le retrait de la copie de préproduction. Un envoi HTTP répété avec la même clé a produit un seul tour. Après fermeture de la première session, la seconde a retrouvé la réponse. Une nouvelle session HTTP sur le Mac a confirmé l’empreinte. Une requête anonyme et une session déconnectée ont été refusées. Le parcours de l’Atelier sur Safari physique reste à vérifier.

## Périmètre technique

- [Atelier](../../../deploy/conversation/workshop.py) limite le travail à un essai à la fois et six demandes par heure. Le chat passe en premier à l’admission. Un essai en cours peut retarder la requête suivante. Après interruption d’un calcul, aucune nouvelle soumission automatique.
- [Interpréteur](../../../deploy/conversation/skills_runtime.py) vérifie un schéma fermé et les extraits de la révision `0ce20a7`. Aucune commande, URL ou instruction libre issue du modèle. Chaque plan est versionné dans le dépôt Git local du profil. La publication sur GitHub est une opération distincte de l’opérateur.
- [Évaluateur](../../../deploy/conversation/evaluate_skill.py) s’exécute dans un processus temporaire avec limites CPU et mémoire. Il produit six cas synthétiques aux valeurs aléatoires et vérifie 24 refus. Le contrôleur exige également la preuve du modèle local, les champs M05, la réduction des appels et les six aperçus réels. Cette évaluation partage l’interpréteur avec le service. Une expertise métier indépendante reste nécessaire pour F29.
- Le pilote ARM utilise des bases, sessions et sockets de chat distinctes, sous le même compte système et avec un seul moteur Qwen. Les essais suivants de l’Atelier utilisent un aperçu en mémoire avant activation atomique. Seules les données de présentation peuvent être activées. Le modèle ne peut modifier ni code, ni tests, ni droits, ni mécanisme de publication.
- Le registre SQLite vérifie la version avant et après activation et à chaque usage. Une règle altérée est retirée. STOP global révoque les sessions, les essais et les règles. Les rapprochements après arrêt ne réémettent pas un travail incertain. Remplacer un fichier de la version contrôlée impose une nouvelle qualification.

## Vérification et exploitation

Depuis la racine du dépôt, sur cette révision, exécuter `python3 -BS evidence/oracle/conversation-2026-12-23/ops/verify_workshop.py`. Le script reproduit la réponse et vérifie qu’un ordre différent est rejeté. Il ne rejoue aucune inférence. Les 25 tests Python ont réussi en local et sur ARM. Deux sessions Chromium de 1280 et 390 pixels ont vérifié le parcours manuel avec un modèle simulé.

Depuis la racine installée sur Oracle, `python3 -BS app/skill_ops.py` vérifie le registre, les archives Git et les aperçus en lecture seule. La minuterie de santé existante appelle aussi ce contrôle toutes les quinze minutes après un échantillon réussi. Consulter `journalctl --user -u jarvis-qualification-sample.service`. En cas de retrait nécessaire, même si le chat ne répond plus, utiliser `python3 -BS app/skill_ops.py --undo ID_COMPLET` avec l’identifiant exact du registre. Cette commande retire uniquement la version désignée. Elle ne modifie aucun droit.

La [répétition de restauration](ops/restore_workshop.py) a relu 11 tours terminés dans une sauvegarde locale avec STOP, contrôlé l’intégrité SQLite et Git et testé deux fois le retrait sur une autre copie. Les sessions et codes ne sont pas restaurés. Cette sauvegarde reste sur le même hôte. Elle ne couvre pas la perte de l’instance. Hermes a sélectionné son journal SQLite DELETE de précaution sur la version système 3.45.1. La qualification d’endurance doit suivre cette nouvelle version.
