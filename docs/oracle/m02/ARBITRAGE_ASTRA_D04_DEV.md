# M02 · Astra choisit ce qui mérite une observation supplémentaire

Astra peut comparer **les questions qui seraient résolues, le coût de la vérification et ce qui peut rester incertain**, sans lancer d'action. Le [consommateur M02](../../../tools/m02_d04_information.py) prend une comparaison documentaire D04 déjà vérifiée et une liste de lectures proposées séparément par le contrôleur. Il ne crée ni tâche, ni file, ni permission à partir de la comparaison.

## Ce qui change

- **Comparer un seul geste.** Une seule lecture proposée peut couvrir jusqu'à quatre libellés sur le même contenu. Les copies identiques n'ajoutent pas de preuve. Un choix qui répond à davantage de questions ne remplace pas un choix destiné à **une autre** question. Le [comparateur Astra](https://github.com/fahimahmedb/JARVIS/blob/44661d5efa3892cd41492a4eeab87c9da9242ea4/research/astra-intelligence/phase2/astra2/strategy.py) ne retire une option que si une autre aide au moins autant pour chaque libellé et ne coûte pas plus. Les différences de coût et les préférences non tranchées restent visibles.
- **Savoir si l'on pourra trancher.** Pour un libellé précis, le [programme d'information Astra](https://github.com/fahimahmedb/JARVIS/blob/44661d5efa3892cd41492a4eeab87c9da9242ea4/research/astra-intelligence/prototypes/information.py) examine les résultats possibles de deux vérifications au plus. Si une correspondance suffit, il indique qu'il faut s'arrêter là. Si l'absence laisse un doute, il propose la suite conditionnelle. Si aucune voie ne garantit de conclure avec le budget disponible, il le dit plutôt que d'inventer une certitude. La réserve reste intacte ; aucun calcul ne suppose des probabilités, des euros ou une durée mesurée.
- **Ne pas confondre l'avis et l'action.** L'avis est lié aux octets du bilan, aux offres et au budget. Une observation locale n'est rendue que pour une option non dominée, sur les octets déjà fournis et exactement liés à cette option. Elle ne modifie pas l'archive et reste à relire. Le plan conditionnel est un calcul pour le contrôleur, pas un deuxième ordonnanceur et pas une autorisation de suivre une branche après changement d'état.

## Résultat sur les preuves disponibles

Sur l'[export D04 publié par M03](https://github.com/fahimahmedb/JARVIS/blob/372bf191360f171703d4cae08b22d6dcaf26e5cf/evidence/dot/m03-service-20261217/terminal.json), le [budget fictif fourni](../../../fixtures/m02/d04-information-offers.json) est de 2 unités dont 1 réservée. Astra conserve **seulement `alpha` dans `brief.txt`** : la copie ne donne rien de nouveau et l'offre à 2 unités entamerait la réserve. Le certificat donne 1 unité dans le pire cas : présence → seuil atteint ; absence → sous le seuil. Je n’ai pas relancé la lecture et je n’ai pas accédé à Oracle. L'[observation locale déjà livrée](PROCHAINE_OBSERVATION_D04_DEV.md), [relue séparément par M04](https://github.com/fahimahmedb/JARVIS/blob/0aa4a0ac126fe08a767508fb2ff368b5562ac0b2/dev/m04/M02-CROSS-CHECK.md), donne effectivement l'absence et **1 contenu sur le seuil de 2**.

Sur une nouvelle fixture qui laisse deux contenus incertains, deux offres ensemble coûtent 3 unités. Avec 3 unités dont 1 réservée, aucune décision n'est garantie. Avec 4 dont 1 réservée, Astra garantit une décision sur le seuil dans les quatre cas modélisés, pour 3 unités au maximum ; si le premier contenu correspond, le deuxième n'est pas nécessaire. Cette preuve concerne seulement le seuil exact de la fixture.

## Vérification reproductible

Utiliser des copies déjà obtenues des trois fichiers épinglés ci-dessus : `terminal.json`, `strategy.py`, `information.py`. Les programmes ne téléchargent pas ces fichiers. Les deux blobs Astra sont vérifiés avant chargement des fonctions pures ; le reste de ces modules n'est pas lancé. La liste explicite des offres et les octets du rapport doivent viser la même capture.

```sh
python3 -S -B -m tools.m02_d04_information \
  --expected-sha256 2c3c0960e7eadf148be9187f9eb0bd24c5661aeb2c932c11bea6c6b0a82369be \
  --offers fixtures/m02/d04-information-offers.json --astra-strategy strategy.py < terminal.json
python3 -S -B -m tools.m02_d04_information \
  --expected-sha256 2c3c0960e7eadf148be9187f9eb0bd24c5661aeb2c932c11bea6c6b0a82369be \
  --offers fixtures/m02/d04-information-offers.json --astra-information information.py \
  --certify-query alpha < terminal.json
python3 -I -S -B tests/m02_d04_astra_information.py strategy.py information.py
```

[Journal](../../../evidence/dot/m02-service-20261217/astra-information.txt) : 14 nouveaux tests ciblés et 12 régressions D04, plus les deux modes du point d'entrée sur l'export exact et le contrôle STOP. Un premier calcul aux scores agrégés éliminait à tort un libellé différent ; le test échouait avant le correctif par libellé. Le certificat est borné à trois groupes encore incertains, deux gestes, références exactes et coûts déclarés. Le plan d'un geste couvre au plus 31 libellés distincts réellement proposés, limite du comparateur épinglé.

**Limite de remise :** l'apport livré est un arbitrage déterministe réutilisable en DEV, pas un effet de l'inférence ni une compétence générale démontrée. Pour un parcours réel, M03 doit apporter une capture récente et admise, les offres effectives antérieures au choix et les contraintes de délai et de coût. M04/M06 gardent la preuve documentaire distincte. Aucun appel de modèle, qualification de boucle, accès à Oracle ou changement du STOP C2.
