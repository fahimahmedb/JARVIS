# M06 — revue consommateur du garde d'entrée R08 science.discriminate

Date : 2026-12-15  
Statut : `PASS_SCOPE_M06_CONSUMER_CONTRACT_REVIEW` / `NO_CHANGE_REQUIRED_FOR_WELL_FORMED_DOMAIN` / `UNKNOWN_COMMITTED_TEST_FILE_EXECUTION_PROVENANCE` / `PARK_ADOPTION_PENDING_M02_REVIEW_AND_SOURCE_INTEGRATION`

## Sujet et séparation des responsabilités

Revue consommateur M06 du candidat R08 `science.discriminate`, après le finding M06 publié dans #7739979470 et le candidat R08 communiqué dans #7752020438. R08 reste auteur du correctif ; M06 examine le contrat du consommateur et la portée de la preuve. Cette revue ne remplace pas l'avis M02 sur les types acceptés par les consommateurs et ne modifie aucun fichier source Astra.

## Identités exactes

- Main JARVIS au contrôle : `6ed8a129be363b1781d72aa482607c0b72e1b470`.
- Astra III source snapshot : `44661d5efa3892cd41492a4eeab87c9da9242ea4`.
- `research/astra-intelligence/phase2/astra2/science.py` : blob `71a281f1179d338ce9fe873266b0b865b94824fa`.
- `research/astra-intelligence/phase2/astra2/strategy.py` : blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`.
- Tests source existants : `research/astra-intelligence/phase2/tests/test_science.py`, blob `4c02a6fdab963d40f4192c361396cff6ae5bfdaa`.
- Branche support R08 : `support/r08-science-discriminate-input-shape-20261215`, HEAD `b601c732b0080029c453c6e2503e1d2949823c57`.
- Reçu R08 : blob `2169a5253fc9177dce7d49bf3fdecc64fcdda931`.
- Patch candidat : blob `220604f277f6cac1cae688257813daa7ed70a891`.
- Fichier de tests ajouté : blob `998177bdea81b9394afc038e593149516a89c6bc`.
- Terminal producteur : blob `10e2c6a96803ac2a9a86de6d830c8384bf35f714`.
- Témoin archivé : blob `34d8f814ce88ce076e5e2fa48b8c352a402ca8b7`.
- Compare R08/main au contrôle : 2 commits ahead / 3 behind ; les six chemins du delta sont exclusivement sous `evidence/r08/science-discriminate-input-shape-20261215/`. Aucun fichier source Astra, main ou ETAT n'est modifié par ce candidat.

## Vérification statique du contrat

Le code source exact confirme :
1. `discriminate` exige déjà `type(models) is dict` et au moins un modèle.
2. Il lit `next(iter(models.values())).keys()` avant la validation des modèles individuels ; un premier `None` provoque donc bien l'exception d'attribut observée par M06.
3. `predict`, appelé ensuite pour chaque modèle, exige explicitement `type(equations) is dict`.
4. Le helper `require` de `strategy.py` lève `ValueError` lorsque le prédicat est faux.

Le patch insère uniquement `require(all(type(m) is dict for m in models.values()))` avant l'accès à `.keys()`. Cette garde est cohérente avec le contrat interne déjà imposé par `predict`, préserve le domaine des entrées bien formées et transforme les valeurs mal formées en refus contrôlé. Le garde n'autorise aucune exécution : le résultat source conserve `execution_authorized=False`.

**Décision sur le code :** `PASS_SCOPE_M06_CONSUMER_CONTRACT_REVIEW` ; aucune correction supplémentaire M06 justifiée sur le domaine examiné. Le finding initial M06 est couvert par la garde candidate.

## Challenge de traçabilité des tests

Le fichier versionné `test_science_input_shape.py` définit la classe `DiscriminateInputShape` et le module attendu est `test_science_input_shape`. Le terminal publié, lui, rapporte les cinq tests sous `test_science.InputShapeRegression` et indique que la commande exécutée est `python3 -I -B -S witness.py`, après décodage de l'archive témoin.

Le terminal prouve que le témoin producteur a exécuté cinq cas de régression et que le candidat scratch a passé 9/9 assertions. Il ne prouve pas, à lui seul, que le fichier de test versionné `test_science_input_shape.py` est le fichier exact exécuté : le nom de module/classe affiché ne correspond pas à ce fichier. Ce constat est un manque de liaison explicite entre artefact versionné et commande, pas une preuve que les tests ont échoué ou que le garde est incorrect.

Pour fermer ce point, le propriétaire R08 doit publier un terminal qui exécute explicitement le fichier versionné ou consigner une correspondance vérifiable entre le fichier et les tests embarqués dans le témoin. M06 ne rejoue pas le témoin et ne fabrique pas une nouvelle suite concurrente.

## Limites, adoption et prochaine action

- Le reçu R08 indique que le patch a été appliqué uniquement dans un arbre scratch initialisé avec les blobs source épinglés ; le graphe d'import complet Astra et le consommateur natif ne sont pas exécutés.
- La revue M02 du contrat consommateur (dict exact attendu, absence de mapping non-dict admissible) n'est pas observée au contrôle.
- Aucune intégration source, revue M02, qualification QA complète, modèle/runtime, projet réel ou mission n'est revendiquée.
- Le candidat R09 dépendant reste DEV-only/PARK ; cette revue ne l'adopte pas.
- Aucun changement des critères I7.g/I7.h, du référentiel N4/N5, du seuil, des droits, du budget ou de l'état d'admission.

**Verdict final :** le correctif est cohérent et minimal pour le contrat de code exact épinglé ; l'exécution du fichier de test versionné reste UNKNOWN faute de liaison de provenance explicite ; l'adoption reste PARK jusqu'à revue M02 et intégration par le propriétaire de la source. Aucun test, modèle, runtime, service, Oracle, Quant ou effet partagé n'a été exécuté par M06 dans cette revue.
