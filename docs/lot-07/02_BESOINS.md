# L07A — besoins
D01 : grant explicite worker/role/projets/capacités, QA/reviewer sans autorité d'exécution dans cette interface.
D02 : réservation atomique dans le scope, aucune mutation de tâche hors scope, notamment pas de PARK global à cause d'une capacité individuelle.
D03 : workers simultanés sur une tâche -> un reçu, sur projets différents -> progrès indépendant.
D04 : STOP, bail expiré et fencing L01 conservés ; résultat distinct de revue indépendante.
D05 : preuve de l'auteur logique et de la génération via événements et reçus, pas de fausse indépendance ou identité authentifiée.
