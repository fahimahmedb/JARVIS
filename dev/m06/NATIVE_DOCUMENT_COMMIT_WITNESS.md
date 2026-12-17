# Revue indépendante du parcours documentaire natif DEV

À partir du [moteur M03 corrigé](https://github.com/fahimahmedb/JARVIS/blob/d9d57a2b7a1a86dd0b8b6b1ede50b096cd18331e/dev/m03/AUTHORIZED-DOCUMENT-QUEUE.md), **33 blobs Git vérifiés** et **12/12** tests exacts rejoués dans une copie à part. Le seul lot positif parcourait sept pièces fictives, une admission signée, un processus détaché, un résultat recompté et une relecture privée. Mauvais signataire ou périmètre, autre commit, remise modifiée, autorisation expirée et STOP ne fournissent aucun crédit indu. La file ordinaire ne peut pas prendre la tâche documentaire et reste utilisable séparément.

## Deux frontières vérifiées en plus

[Deux tests supplémentaires](test_authorized_document_interrupted_commit.py), sur le même moteur exact : **STOP puis RESUME global** et **STOP puis RESUME du projet seul**, entièrement effectués sur une deuxième connexion *après* retour de la recomputation par M04 et *avant* son enregistrement final par M03. Dans les deux cas, les deux appels attendus étaient sur le même bail ; le résultat est BLOCK (`STOP_EFFECT_OUTCOME_UNKNOWN`), la tentative reste à 1 et aucun reçu n’est inscrit. Une nouvelle itération ne sélectionne pas l’ancienne tâche après la reprise.

Rejouer les tests additionnels dans une copie de recette DEV du pin M03 indiqué, avec ce fichier ajouté à `dev/m06/` :

```sh
python3 -B -S -m dev.m06.test_authorized_document_interrupted_commit
```

Dépôts, signatures Ed25519, bases et processus du test sont temporaires. Pas de lecture du lot réel, d’essai sur Oracle, de nouvelle inférence, de réception iPhone ou de déploiement. Ces assertions concernent l’enregistrement local de la remise, pas l’atomicité d’un futur canal réseau.
