# M02 · Réutiliser un avis D04 uniquement pour la bonne demande en attente

Ce composant relie une observation proposée par Astra à une demande **nouvelle**, distincte de celle qui a produit le rapport D04. Il ne consulte pas la file, n’ouvre pas de document, ne prend aucun bail et ne décide pas d’une admission. Le contrôleur M03 doit fournir la projection de la demande et le pin de son manifeste, puis refaire ses validations dans sa propre transaction. Une projection double est utilisée dans la recette M02 ; raccord au vrai producteur à confirmer.

## Résultat de la recette

Le [rapport DEV M03 épinglé](https://github.com/fahimahmedb/JARVIS/blob/372bf191360f171703d4cae08b22d6dcaf26e5cf/evidence/dot/m03-service-20261217/terminal.json), le [comparateur Astra épinglé](https://github.com/fahimahmedb/JARVIS/blob/44661d5efa3892cd41492a4eeab87c9da9242ea4/research/astra-intelligence/phase2/astra2/strategy.py) et les [offres M02](../../../fixtures/m02/d04-information-offers.json) donnent une seule option utile : vérifier `alpha` dans `brief.txt`, pour une unité sans toucher à la réserve. La copie déjà représentée n’ajoute rien. Ce lot n’a effectué **aucune** lecture supplémentaire ; voir l’observation historique séparée [PROCHAINE_OBSERVATION_D04_DEV](PROCHAINE_OBSERVATION_D04_DEV.md).

11 tests vérifient le positif sur les octets du vrai rapport synthétique et refusent les erreurs de projet, source, objectif, vieux dossier, STOP, reprise, budget, manifeste et option retouchée. Une génération différente n’interdit pas toute nouvelle analyse : elle invalide l’ancien conseil. Les résultats restent `authority_granted:false`, `execution_authorized:false` et `task_finish:NOT_EXECUTED`.

```sh
PYTHONPATH="$PWD" python3 -S -B tests/m02_d04_preclaim_consumer.py \
  terminal.json strategy.py fixtures/m02/d04-information-offers.json
```

Les deux fichiers externes à la branche doivent être des copies déjà obtenues des liens épinglés ci-dessus. Ce test n’emploie pas Oracle, Qwen, les sept pièces réelles ni un service déployé.
