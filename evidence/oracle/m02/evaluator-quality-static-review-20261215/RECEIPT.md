# M02 — revue statique de la qualité des évaluateurs

Date : 2026-12-15  
Base vérifiée : `main` / `354f7ef4d2add598ba7a3e6d0bd255199c3f59d9`  
Périmètre : lecture statique des critères M02 et de l'évaluateur C2 existant. Aucun runtime, modèle, terminal Oracle, opération en attente ou effet partagé n'a été lancé ou modifié.

## Sources primaires et identités

- `tools/oracle_decision_benchmark.py` — blob `6abe8a60ecfc686df6a566028bf6b25f0ac90dcc`.
- `fixtures/oracle/decision-v1.json` — blob `066dc1bc752b514414e7741e01ac5b53cfef26fe`.
- `tests/test_model.py` — blob `fae21fdc9b87beb6d531b5c24d85dfee78b90aec`.
- `docs/oracle/m02/03_SFD.md` — blob `1cadef94e86a5cd04505f11bfc88dbaf8e52b72f`.
- `docs/oracle/m02/04_STRATEGIE_TESTS.md` — blob après clarification `540ada3b65251d5fba7371944d30290b7fdd80d9`.

## Constatations

### F1 — provenance du release non liée au code réellement exécuté

Dans `tools/oracle_decision_benchmark.py`, les arguments `--release` sont validés comme une chaîne hexadécimale de 40 caractères (lignes 49–50, 60–61), puis enregistrés tels quels dans les métadonnées (ligne 71). Le programme ne compare pas cette valeur au HEAD Git, ni aux blobs des sources réellement chargées.

**Conséquence :** une chaîne SHA arbitraire au bon format peut être enregistrée comme identité du release. C'est une déduction directe du chemin de validation, pas un run exécuté. La traçabilité du résultat n'est donc pas auto-vérifiée.

### F2 — corpus calculé et journalisé, mais non épinglé par l'évaluateur

`load_corpus()` valide la structure, les 10 cas et les 3 PARK, puis calcule le SHA-256 du fichier (lignes 19–35). Aucun SHA-256 attendu préenregistré ni lien obligatoire entre le corpus et le release n'est comparé avant l'évaluation.

**Conséquence :** une version différente mais structurellement valide du corpus peut être notée ; le hash différent sera journalisé, mais ne provoquera pas de refus. Le champ `expected_index` accepte aussi `True` et `False`, car le test d'appartenance à `(0, 1, None)` ne vérifie pas le type exact ; en Python, `bool` est un sous-type de `int`. Ce cas n'a pas été exécuté.

### F3 — couverture de tests de l'évaluateur non démontrée

`tests/test_model.py` couvre le contrat du `LocalBackend` (transport, identité déclarée, réponses, refus, limites), mais n'importe ni ne teste `oracle_decision_benchmark.py`. Le répertoire `tests/` au HEAD examiné ne contient pas de test dédié à `load_corpus`, `summarize`, au contrôle `--release` ou aux seuils du benchmark.

**Conséquence :** les propriétés de notation et de provenance de l'évaluateur ne sont pas couvertes par un test dédié dans l'arbre examiné.

### F4 — portée limitée, correctement annoncée mais non extrapolable

Le benchmark porte sur 10 cas synthétiques et déclare explicitement `scope = synthetic decision benchmark only` et `promote_supervisor = false`. La SFD M02-INT et la stratégie TI01–08 sont prospectives ; la campagne est marquée `NOT_EXECUTED`.

**Conséquence :** même un futur PASS C2 ne qualifierait ni le raisonnement adaptatif INT01–08, ni N4/N5, ni une intelligence générale. La campagne TI doit rester distincte et employer ses oracles et partitions propres.

## Contre-exemples matériels

- Contre-exemple de provenance déductible : une valeur `--release` composée de 40 zéros satisfait le contrôle regex visible ; aucun contrôle de correspondance au HEAD n'apparaît dans le programme.
- Contre-exemple de gel du corpus déductible : remplacer un libellé ou un `expected_index` tout en conservant 10 cas et 3 PARK satisfait les contrôles structurels visibles ; le nouveau hash est seulement enregistré.
- Contre-exemple de type déductible : `expected_index: true` passe le test d'appartenance et est utilisé comme index 1.

Aucun de ces contre-exemples n'a été injecté dans le dépôt ou exécuté.

## Décision et limites

- `PARK_C2_EVALUATOR_REPAIR` : ne pas modifier ni exécuter le benchmark C2 dans ce lot, conformément à l'exclusion des opérations en attente. Avant une future exécution C2, traiter au minimum l'épinglage release/corpus, le contrôle de type strict et les tests dédiés.
- `PASS_SCOPED_M02_TI_SPEC_CLARIFICATION` : la stratégie prospective TI01–08 précise maintenant l'indépendance des évaluateurs, la fiabilité inter-évaluateurs, les contre-épreuves de style/injection, la séparation des axes et la contamination du jeu final.
- Aucun modèle lancé ; aucune requête réseau vers le modèle ; aucun accès Oracle ; aucune installation, dépense, modification de service, de permission, de fichier de runtime ou de donnée Quant.
- Tests prévus : tests unitaires isolés du parseur de corpus, de la fonction de verdict, de l'épinglage de release/corpus et des contre-exemples ci-dessus, uniquement dans un lot C2 ultérieur admis.
- Tests réellement exécutés : aucun. Vérification réalisée ici : lecture des blobs exacts au HEAD, contrôle du diff du document M02-TI et relecture du contenu publié.
- Revue indépendante : non effectuée ; ce reçu est une revue statique M02, pas une qualification indépendante ni une preuve runtime.
