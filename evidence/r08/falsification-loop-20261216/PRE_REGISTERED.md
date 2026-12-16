# F01 / C11 — pré-enregistrement du cycle de falsification synthétique

**Statut :** protocole gelé avant l'exécution confirmatoire.  
**Périmètre :** DEV synthétique uniquement ; aucun modèle, runtime, Oracle, Quant ou projet réel.

## Question

Le couple existant `science.discriminate` → `science.falsifiers` sélectionne-t-il un diagnostic qui sépare deux explications rivales, tout en refusant de traiter un placebo, une observation manquante ou un modèle incompatible comme une confirmation ?

## Hypothèses rivales

- **H_M — médiation :** `load` agit sur `late` par l'intermédiaire de `queue`. À état initial `load=queue=late=True`, l'intervention `do(queue=False)` prédit `late=False`.
- **H_C — cause commune :** `load` détermine `queue` et `late` séparément. Au même état initial, `do(queue=False)` prédit `late=True`.

Les deux modèles doivent reproduire exactement l'observation de base `load=True, queue=True, late=True`.

## Diagnostic et placebo

- **Diagnostic primaire :** `do(queue=False)`, lecture de `late`, coût synthétique 1.
- **Placebo négatif :** `do(noise=True)`, lecture de `late`, coût synthétique 1 ; les deux hypothèses prédisent `late=True`.
- Budget de sélection transmis à `discriminate` : 1 unité. Le placebo est un contrôle fixe séparé ; budget synthétique total du protocole : 2 unités. Ces unités ne représentent ni euros, ni latence, ni coût réel.

## Critères gelés avant observation

1. `discriminate` doit conserver H_M et H_C et sélectionner exclusivement `queue_cut`, avec une partition `False=[H_M]`, `True=[H_C]`.
2. Pour une vérité synthétique H_M, `falsifiers` doit contredire H_C sur `queue_cut_late` et ne pas contredire H_M. Le résultat inverse est exigé pour la vérité synthétique H_C.
3. Le placebo doit rester `True` dans les deux mondes. S'il vaut `False`, les deux hypothèses sont invalidées par le contrôle négatif ; aucun vainqueur n'est retenu.
4. Une observation primaire absente ou non booléenne reste `unknown` pour les deux hypothèses ; elle ne vaut jamais succès.
5. Un baseline incompatible doit produire `MODEL_MISS` sans design.
6. Un budget nul doit produire aucun design et `execution_authorized=False`.
7. Le placebo seul ne doit pas être présenté comme discriminant.

## Oracle et limites

L'oracle de référence est une petite fonction déterministe séparée de `science.predict`, écrite directement à partir des deux équations ci-dessus. Il génère uniquement des sorties synthétiques. Le protocole vérifie le comportement du mécanisme, pas la vérité d'une relation causale réelle, la qualité d'un modèle, l'originalité scientifique, une capacité N4/N5 ou une adoption.

## Sources épinglées

- Astra II `science.py`, commit `44661d5efa3892cd41492a4eeab87c9da9242ea4`, blob `71a281f1179d338ce9fe873266b0b865b94824fa`.
- Astra II `strategy.py`, même commit, blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e` ; seuls les helpers importés par `science.py` sont extraits dans `strategy.pyfrag`.
