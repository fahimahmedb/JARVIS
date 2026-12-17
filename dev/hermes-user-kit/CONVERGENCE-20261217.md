# JARVIS — M01/M02 : déblocage acquis, convergence vers la complétude des objectifs du projet

**Le blocage de l’aller-retour texte Hermes → Qwen → Hermes est levé sur l’instance Oracle ARM existante.** Les agents peuvent maintenant converger vers la **complétude des objectifs du projet** : qualifier la boucle avec outil, établir l’autonomie et la reprise du service, puis valider le traitement d’une vraie mission, son accès mobile et le rattachement de la preuve à la mission. La livraison n’est ni la cible de convergence ni acquise.

Ce n’est plus un test simulé : le 17 décembre 2026, Hermes a envoyé une unique requête au vrai Qwen épinglé, le serveur a achevé une génération en 27 tokens, et la réponse finale de Hermes a correspondu exactement à la réponse sur le socket privé. Durée totale : 67,28 s. Le test a été exécuté sous un compte non administrateur et le processus de test a été arrêté. [Reçu du test texte réel et empreintes](https://github.com/fahimahmedb/JARVIS/blob/6d2a08df3c0e3a35c9cb7cff09901c79462a8520/dev/hermes-user-kit/oracle-arm-text-canary-20261217.json).

Cette preuve **ne valide pas** le scénario où le modèle appelle un outil, la file de vraies missions, la reprise après redémarrage ni la disponibilité en production. L’ancien lanceur et C2 n’ont pas été rejoués, et rien n’a été fusionné sur `main`.

| Rôle | Contribution à la complétude des objectifs |
| --- | --- |
| M01 + M02 | Qualifier un canari dev borné : le vrai Qwen demande un outil de test déterministe sans effet externe ; Hermes l’exécute une fois et lui renvoie le résultat ; le modèle produit un résultat final vérifiable. M01 lie la preuve au serveur et au modèle réellement exécutés ; M02 vérifie les échanges natifs Hermes. |
| M03 + M04 | Raccorder le chemin qui admet, traite et restitue une vraie mission documentaire identifiable, plutôt que réutiliser une exécution de test. |
| M05 + M06 | Vérifier que le résultat est accessible via l’interface prévue et qu’il reste attribué à la bonne mission après interruption ou reprise. |

La qualification d’outil et la recette du service autonome sont des jalons séparés. Le constat est partagé en DEV pour permettre aux rôles de se coordonner ; il ne vaut ni validation de production ni autorisation de fusion ou déploiement.
