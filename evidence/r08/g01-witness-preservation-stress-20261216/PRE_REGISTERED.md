# R08 — G01, conservation bornée des témoins de score égal

Statut : PRÉENREGISTRÉ — avant toute exécution du témoin.

## Question décisionnelle

La primitive exacte `resources.assign → team.choose` peut-elle conserver les affectations distinctes qui partagent le même vecteur de qualité/coût jusqu'à ce que le consommateur décide s'il doit demander une préférence, sans dépasser le domaine déjà admis ?

## Hypothèses et décision gelées

- H0 (source actuelle) : `alternatives.setdefault(score, ...)` ne conserve qu'un seul témoin par score. Si plusieurs équipes non dominées partagent ce score, le consommateur peut voir une seule option et ne pas demander de préférence.
- H1 (candidat R08) : stocker l'ensemble des témoins distincts par score, les restituer dans un ordre déterministe et renvoyer `UNKNOWN` au dépassement de la borne explicite. Aucun arbitrage arbitraire, aucune troncature.

La seule correction candidate porte sur `resources.assign`. `team.choose`, les seuils, les coûts, les critères et les autres sources restent inchangés.

## Sources exactes gelées

Snapshot Astra III : `44661d5efa3892cd41492a4eeab87c9da9242ea4`.

- `astra2/resources.py` — blob `f73922d7ad2033780583259e5c3887067f3775cd`.
- `astra3/team.py` — blob `e473156d8d909c3ccc307eb9da928b2ab7ab143e`.
- `astra2/strategy.py` — blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`.
- `astra2/reasoning.py` — blob `01077c32daca298831cd6ad26a8d795e6fe630c6`.
- `astra2/evidence.py` — blob `137383196ff4c4dc61f27bf937859edf06decdf5`.

La revue M06 G01 constate le défaut sur la composition exacte et attribue le correctif source à M03 : [reçu M06](https://github.com/fahimahmedb/JARVIS/blob/m06/r08-g01-exact-assign-consumer-review-20261216/evidence/m06/r08-g01-exact-assign-consumer-review-20261216/RECEIPT.md). La réparation ultérieure de l'archive R08 est déjà vérifiée ; elle ne ferme pas le défaut fonctionnel.

## Fixtures et critères préenregistrés

1. **Composition à trois paires dépendantes.** Six tâches réparties en trois paires ; chaque tâche offre un bid solo commun (qualité 5) et trois spécialistes propres à sa paire (qualité 10), coûts identiques. Les dépendances imposent un producteur commun par paire. Il existe 64 affectations admissibles et 27 équipes spécialistes non dominées de score identique. Résultat attendu : source actuelle = une seule équipe survivante ; candidat = `PREFERENCE_REQUIRED` avec 27 témoins distincts.
2. **Borne maximale.** Six tâches indépendantes, quatre producteurs distincts par tâche, mêmes qualités/coûts : exactement `4^6 = 4096` témoins admissibles de score identique. Résultat attendu : le candidat restitue les 4096 témoins, sans troncature, et le même ordre canonique après inversion de l'ordre des bids.
3. **Dépassement du domaine.** Sept tâches, hors contrat gelé (maximum six). Résultat attendu : `team.choose` retourne `UNKNOWN`, jamais une sélection partielle.

Tous les résultats doivent conserver `execution_authorized=false`. L'oracle du test compte les affectations explicitement énumérées ; aucune note humaine ni préférence n'est inventée.

## Exécution et limites

Après ce commit seulement, exécuter le témoin local isolé sous CPython 3.13.5. Les fonctions `assign`, `choose`, `frontier`, `impact` et `fits` proviennent des blobs exacts ci-dessus. Les imports non sollicités par ces chemins seront des stubs qui échouent s'ils sont appelés ; ils ne constituent pas les fonctions testées.

Aucun modèle, runtime, Oracle, Quant, projet réel, corpus externe, holdout caché, secret, accès supplémentaire, coût ou effet partagé. Aucun patch appliqué à la source M03, aucune modification de `main` ou `ETAT.md`, aucune intégration ou promotion. Le résultat est un candidat DEV R08 ; M03 reste propriétaire du correctif source et une revue distincte reste obligatoire.

## Décision de sortie

- PASS borné si les trois critères sont satisfaits.
- FAIL si le candidat perd un témoin, choisit arbitrairement, dépasse la borne sans `UNKNOWN`, ou change les critères.
- UNKNOWN si les sources exactes, l'exécution ou l'oracle ne peuvent être établis.
- Même en PASS : PARK pour l'adoption jusqu'au correctif du titulaire, à sa revue distincte et à une nouvelle consommation M06.
