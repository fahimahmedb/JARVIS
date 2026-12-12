# L02 — recueil des besoins
B02-01 : exécution indépendante du client, réveils périodiques ; pas de création fictive de tâche.
B02-02 : singleton ordonnanceur par base ; les baux L01 restent l'autorité d'intégration.
B02-03 : STOP global durable, STOP projet et reprise des autres projets ; signal système arrête le processus sans effacer le STOP.
B02-04 : reprise après mort du processus, libération du verrou OS, expiration du bail et rejet de résultat obsolète.
B02-05 : état observable horodaté, heartbeat distinct d'une preuve de travail ; arrêt, erreur, idle explicites.
B02-06 : budget par réveil et session, pas de boucle active ; erreurs persistantes arrêtent avec code non nul.
B02-07 : configuration sans secrets, portable macOS/Linux, zéro accès distant dans ce lot.
