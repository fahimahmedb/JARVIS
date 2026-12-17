# Autorisation propriétaire : canari autonome Qwen + outil mémoire sur Oracle ARM

Le propriétaire a confirmé que ce nouvel essai peut être exécuté et répété **si nécessaire**, sans redemander une confirmation à chaque répétition, tant que tous les éléments de ce périmètre restent inchangés.

- Instance Oracle ARM déjà disponible, compte ordinaire non administrateur, banc jetable privé du projet.
- Vrai Qwen épinglé, vrai client Hermes ; un seul type d’outil et au plus un appel. La fonction est déterministe et ne lit qu’une constante synthétique en mémoire. Aucun accès de l’outil aux fichiers, au réseau, à un corpus, à un service externe ou à un effet sur l’hôte.
- Socket Unix privé entre Hermes et le serveur, sockets IP bloquées pour l’essai. Arrêt et vérification du nettoyage à la fin, pas de service persistant.
- Pas de lanceur privilégié historique, pas de C2 historique ni de changement Quant, production, comptes ou droits. Ne jamais présenter le résultat comme autorisation d’un autre essai ou comme déploiement.
- Conserver un reçu qui distingue un démarrage de modèle, un appel natif d’outil, son résultat retourné au modèle et la réponse finale réellement reçue. Les répétitions ne peuvent pas assouplir les conditions de preuve.

Cette note consigne l’accord du propriétaire pour le parcours précis. Elle n’écrase aucune autre limite et ne déclenche pas de réexécution par elle-même.

## Exécutions et résultat confirmé

- **Premier essai, 17 décembre 2026 :** Qwen s’est chargé et a commencé le premier calcul, mais le délai implicite non stream de 90 s a interrompu l’appel avant qu’un outil soit vérifié. Sortie 1 après 124,31 s ; le banc s’est arrêté.
- **Nouvel essai, même périmètre :** arrêt non stream réglé à 185 s, transport borné à 195 s, SDK à 200 s, budget Hermes 420 s et superviseur externe 465 s. Le vrai Qwen a émis exactement un appel natif, Hermes a exécuté la fonction mémoire puis réinjecté le résultat, et le second retour Qwen contenait la valeur exacte. Deux générations non tronquées (35 puis 40 tokens en sortie), sortie 0 en **180,70 s**.
- **Délai recalculé en DEV hors Oracle :** les fonctions du vrai Hermes épinglé donnent 90,0 s au non-stream avec l’ancien réglage destiné au streaming et 185,0 s avec le nouveau réglage non-stream. Cette relecture n’a démarré aucun modèle.
- **Nettoyage vérifié séparément à 16:11:13 UTC :** aucun processus `llama-server` ni socket des deux essais ne reste ; les sources Hermes suivies n’ont pas changé.
- [Reçu du canari réel](https://github.com/fahimahmedb/JARVIS/blob/6bb56c221ce0989dc4b1e47ed421b1837f770f8f/dev/hermes-user-kit/oracle-arm-pure-tool-canary-20261217.json). Ce succès n’est ni le C2 historique ni la qualification d’une vraie mission, d’un service permanent ou d’une réception iPhone.

**Rappel propriétaire :** l’accord est pérenne pour une répétition autonome de ce canari précis. Ne pas redemander le même accord si une nouvelle exécution est nécessaire et que le périmètre ci-dessus est inchangé ; ne pas répéter sans nécessité. Une portée élargie n’est pas incluse. Aucune exécution supplémentaire n’a suivi le PASS.
