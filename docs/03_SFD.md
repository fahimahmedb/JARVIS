# SFD — pilote déterministe v0.1
## Acteurs et frontières
OWNER via CLI locale ; ordonnanceur ; worker déterministe ; contrôleur/vérificateur. SQLite = état opérationnel seulement ; fixtures synthétiques = sources figées. Aucun réseau, aucun shell fourni par une tâche, aucun modèle, aucun accès aux projets réels. La CLI n'est pas une barrière contre le propriétaire Unix : isolation adversariale réelle ultérieure.
## Modèle de données
projects(id, stopped, last_served), control(global_stop, sequence), tasks(id, project, operation, input, expected, priority, capability, status, owner, generation, lease_until, attempts, reason), receipts(task_id UNIQUE, generation, preuve), events, quota de test. Identité SHA256 canonique du projet, opération, entrée et résultat attendu ; libellé exclu. Opérations autorisées : hash d'un fichier fixture, comptage des lignes d'une fixture. Pas de chemin absolu, traversée ni lien symbolique. Aucune écriture de tâche hors SQLite.
## Transitions
PENDING -> LEASED -> DONE_VERIFIED ou BLOCK/UNKNOWN/PARK ; expiration -> PENDING avec nouvelle génération lors de la réservation ; STOP global/projet révoque les baux, persiste, aucune réservation jusqu'à reprise OWNER. Ancien jeton refusé. NO_CHANGE_REQUIRED à la soumission redondante ; IDLE_NO_ADMISSIBLE_WORK si aucune tâche utile. Capability non disponible => PARK ciblé, reprise explicite lorsque disponible.
## Ordonnancement
BEGIN IMMEDIATE, transaction unique pour réservation, priorité interne et rotation des projets par dernière attribution. Un seul worker actif recommandé ; plusieurs claims distincts possibles en test. Délais wall-clock locaux (dérive à qualifier sur Oracle), jeton de génération contrôlé lors de finalisation. Limite d'essais.
## Vérification
Worker lit une fixture et propose résultat avec digest. Contrôleur relit indépendamment les octets et compare à la référence pré-déclarée et à la proposition. DONE et reçu dans une seule transaction. Aucun effet externe dans ce lot, donc pas de promesse exactly-once externe. Les calculs peuvent être rejoués, l'intégration ne doit pas l'être.
## Pannes, sauvegarde, sécurité
Journal DELETE et synchronous FULL ; version SQLite actuelle non qualifiée pour WAL. Vérifier intégrité avant ouverture opérationnelle, échec fermé. Backup API SQLite vers nouveau fichier, restauration vers nouveau chemin, jamais écraser l'état actif. Les contenus hostiles sont des données. API interdite par absence d'implémentation réseau ; quota simulé sans appel. Pas de service permanent, port ouvert, accès secrets ni déploiement.
## Interfaces
CLI : init, seed, status, run-once, run, stop/resume, backup, restore. Test de concurrence par processus, restart par interruption réelle d'un processus de test, fixtures figées. Interface PWA/Oracle/model adapter après qualification et seconde recherche.
## Traçabilité
B01/B06 -> ordonnanceur ; B02 -> leases/fence ; B03 -> vérificateur et reçus ; B04/B05/B10 -> allowlist statique sans egress ; B07 -> intégrité, backup ; B08 -> CLI (PWA PARK) ; B09 -> tests. Les tests de reboot machine, iPhone, réseau, modèle, endurance sont distincts et ne peuvent être déclarés réussis par ce pilote local.

## Précisions de qualification avant livraison
Identité fonctionnelle = projet, opération, nom de fixture, SHA256 de source gelé. Une variante de libellé est un doublon ; une divergence de résultat attendu ou de capacité pour la même identité est refusée, et non une seconde tâche. Chaque reçu lie le SHA attendu au SHA relu. Les leases peuvent être renouvelés avec le même fencing token. Les fichiers sont ouverts en lecture seule sans suivre les liens symboliques. L'intégrité structurelle SQLite et la bijection tâche DONE/reçu sont contrôlées à l'ouverture. Les tests de quota restent synthétiques (aucun fournisseur, aucun appel réseau) ; la sécurité OS contre un processus hostile n'est pas encore qualifiée.
