# R08 — pré-enregistrement : dénominateurs de calibration par métrique

Date : 2026-12-16  
Statut : `PRE_REGISTERED_NOT_RUN`  
Type : test de consommateur DEV synthétique sur la fonction Astra `calibration` ; candidat d'agrégation evidence-only.

## Question décisionnelle

Quand la couverture varie entre origines, un seul vecteur de poids peut-il agréger correctement Brier, coverage et risk après abstention ? Le source Astra calcule Brier sur toutes les lignes, coverage sur toutes les lignes et risk uniquement sur les prédictions au-dessus du seuil. Le test doit vérifier si les dénominateurs restent distincts au niveau agrégé.

Ce lot prolonge le reçu R08 origin-calibration, qui utilisait 50 % de couverture dans chaque origine : dans ce cas particulier, les poids population et les poids des réponses coïncident. Aucun résultat de ce reçu n'est rejoué.

## Hypothèses gelées

- **H0 — poids uniques** : les poids population `N_h/N` suffisent pour agréger Brier, coverage et risk conditionnel après abstention.
- **H1 — dénominateurs distincts** : Brier et coverage se rapportent à toutes les observations assignées, tandis que risk se rapporte aux seules observations répondues ; avec couverture inégale, un poids unique produit au moins un agrégat incorrect.

## Sources primaires épinglées

- JARVIS `main` au démarrage : `a4b6477765ea68a582e26a22e2b3890a1314e4f9` ; `ETAT.md` blob `4ee89cbb86fa01b08664764aacec07760607f005`.
- Astra phase2 snapshot `44661d5efa3892cd41492a4eeab87c9da9242ea4` : `astra2/evaluation.py` blob `12b8d1c297594f691a1350aa58c685b1d6af3fb7`, fonction `calibration` SHA-256 `dc2b5718f44da91823c6e42d13de5a030b2279461c15fffbebc08b55fe09b9a2` ; `astra2/strategy.py` blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`, helper `require` SHA-256 `e8266987203d9b2be14a7bc4976d55795744d149748b4f8d27ebf9c148b9cabe`.
- R08 origin-calibration antérieur : branche `support/r08-origin-calibration-provenance-repair-20261216` @ `5c321e45883c99f7b9fe1117f91ee6e3899975de`, reçu blob `44832716ffe7f437a7e0ab4c6e2733bc769b6783` ; résultats blob `7ae0bc1d23fe2a2bbeedab38f5d2bab10fc0b4e2`.
- Revue M06 déjà consommée : branche `m06/r08-origin-calibration-consumer-review-20261216` @ `0e7b84909cedf1a5f936b42ea8fc82bb465a482e`, reçu blob `79af41dcf906b8a8798da78d9f82cd8ce4b29146` ; recontrôle `m06/r08-origin-calibration-integrity-recheck-20261216` @ `76222aea6306033ca9364fe9e49566a228f35aac`, reçu blob `5591789fc3d43403a8b04ac925ea6506a54b0d2a`.

La fonction `calibration` sera exécutée depuis le fragment source exact épinglé, avec ses dépendances `mean`, `isfinite` de la bibliothèque standard et `require` exact. Aucun code Astra source ne sera modifié.

## Fixture et métriques gelées

Seuil unique : `0.7`. Origine A : 900 lignes, 810 réponses (`p=0.8`), dont 729 correctes et 81 incorrectes ; 90 abstentions (`p=0.2`), toutes answerable. Origine B : 100 lignes, 20 réponses (`p=0.8`), dont 10 correctes et 10 incorrectes ; 80 abstentions (`p=0.2`), toutes answerable.

- Estimand Brier : moyenne quadratique sur toutes les lignes assignées.
- Estimand coverage : nombre de réponses / toutes les lignes assignées.
- Estimand risk : erreurs / réponses au-dessus du seuil uniquement.

Contrôle négatif préenregistré : conserver les mêmes risques conditionnels (A 10 %, B 50 %) mais imposer 50 % de coverage dans chaque origine ; les poids population et les poids des réponses doivent alors coïncider pour risk.

## Critères avant exécution

- La fonction source exacte doit avoir le SHA-256 épinglé avant compilation/exécution.
- Vérifier les résultats par origine et sur la population concaténée avec la fonction Astra exacte.
- H1 est soutenue si l'agrégat risk pondéré par `N_h/N` diffère de l'appel pool exact d'au moins 2 points de pourcentage.
- Vérifier que Brier et coverage poolés concordent avec une pondération par population, tandis que risk poolé concorde avec une pondération par nombre de réponses.
- Vérifier qu'une pondération Brier par nombre de réponses donne un résultat différent de Brier poolé d'au moins `0.0004`.
- Le contrôle négatif à couverture égale doit rendre le risk population-pondéré identique au risk poolé.
- Le candidat d'agrégation doit renvoyer `None/UNKNOWN` pour risk si aucune ligne n'est répondue ; aucun `0` implicite.
- Vérifier permutations invariantes, validation des entrées, et aucune promotion.

## Candidat minimal

Un helper evidence-only `pool_metrics` agrège les statistiques suffisantes en conservant les dénominateurs : Brier sum / `N`, réponses / `N`, erreurs / réponses. Il ne crée ni identité d'origine, ni politique d'allocation, ni schéma produit. L'alternative la plus simple reste de concaténer les lignes et d'appeler directement `calibration` une fois.

## Limites / interdictions

Données synthétiques uniquement ; pas de modèle, corpus réel, holdout réel/masqué, Oracle, Quant, runtime, scheduler, service, projet réel, credential, permission ou transaction. Aucun patch Astra, seuil, corpus, `main`, `ETAT.md`, PR, mandat ou STOP modifié. C2 reste `STOP/NON_EXECUTED`, N4/N5 `BLOCK`. Aucun coût ni activation. Résultat non confirmatoire, sans qualification produit.
