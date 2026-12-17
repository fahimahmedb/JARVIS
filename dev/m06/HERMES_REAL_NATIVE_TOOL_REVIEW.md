# Canari Oracle ARM : revue indépendante du vrai outil natif

**Résultat du [reçu M01–M02](https://github.com/fahimahmedb/JARVIS/blob/6bb56c221ce0989dc4b1e47ed421b1837f770f8f/dev/hermes-user-kit/oracle-arm-pure-tool-canary-20261217.json)** : un aller-retour du vrai Hermes avec le vrai Qwen et **un outil déterministe borné en mémoire**. La première tentative a expiré sans appel natif vérifié ; elle ne compte pas comme succès. La seconde s’est terminée avec code 0 en **180,7 s**.

## Ce que le résultat établit

- Deux réponses HTTP 200 associées au même processus et aux poids attendus dans le reçu. La première comporte un appel structuré d’outil et aucun texte ; la seconde, aucun nouvel appel et un texte exact de 49 octets correspondant au résultat de l’outil.
- Deux générations serveur non tronquées (35 puis 40 jetons), un appel natif. Le reçu intérieur a été capturé **avant** le nettoyage ; le résultat superviseur puis le recontrôle indépendant attestent zéro processus/socket de recette restant.
- Le texte Oracle sans outil et le vrai Hermes au fournisseur simulé constituent deux preuves plus anciennes et différentes. On ne les additionne pas pour inventer un deuxième essai réel d’outil.

## Vérifié par M06, sans accès Oracle

J’ai relu le blob Git du reçu (`e41d6f5d1991b3d1a0e1a4e137a066034d6fc926`), recalculé les quatre SHA-256 du code versionné enregistrés dans le reçu, examiné sans exécuter le chemin du témoin et comparé les formes des réponses, la génération et le nettoyage. Le commit d’autorisation référencé correspond bien au canari mémoire limité. Le [lecteur M02](https://github.com/fahimahmedb/JARVIS/blob/159d98ae5d1171d280662021bc3b638783a7b57d/dev/hermes-user-kit/ORACLE-NATIVE-TOOL-REFERENCE.md) a passé **12/12** de nouveau, des trois reçus expurgés et épinglés : réel texte, simulé causal et réel natif, sans conférer d’autorité.

Cette relecture contrôle la cohérence des preuves publiées. Elle ne constitue ni une observation directe d’Oracle par M06, ni un rejeu du modèle, ni une validation du lancement historique, du service permanent, de l’admission ou lecture réelle des sept pièces, de la restauration ou du canal iPhone.
