# Autorisation propriétaire : canari autonome Qwen + outil mémoire sur Oracle ARM

Le propriétaire a confirmé que ce nouvel essai peut être exécuté et répété **si nécessaire**, sans redemander une confirmation à chaque répétition, tant que tous les éléments de ce périmètre restent inchangés.

- Instance Oracle ARM déjà disponible, compte ordinaire non administrateur, banc jetable privé du projet.
- Vrai Qwen épinglé, vrai client Hermes ; un seul type d’outil et au plus un appel. La fonction est déterministe et ne lit qu’une constante synthétique en mémoire. Aucun accès de l’outil aux fichiers, au réseau, à un corpus, à un service externe ou à un effet sur l’hôte.
- Socket Unix privé entre Hermes et le serveur, sockets IP bloquées pour l’essai. Arrêt et vérification du nettoyage à la fin, pas de service persistant.
- Pas de lanceur privilégié historique, pas de C2 historique ni de changement Quant, production, comptes ou droits. Ne jamais présenter le résultat comme autorisation d’un autre essai ou comme déploiement.
- Conserver un reçu qui distingue un démarrage de modèle, un appel natif d’outil, son résultat retourné au modèle et la réponse finale réellement reçue. Les répétitions ne peuvent pas assouplir les conditions de preuve.

Cette note consigne l’accord du propriétaire pour le parcours précis. Elle n’écrase aucune autre limite et ne déclenche pas de réexécution par elle-même.
