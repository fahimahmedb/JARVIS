# M02 DEV — garde stricte du schéma du corpus évaluateur (15/12/2026)

Statut : **DEV CANDIDAT / PR #91 EN BROUILLON / NON FUSIONNÉ / AUCUNE QUALIFICATION DU MODÈLE**.

## Périmètre et séparation

Lot indépendant limité au chargeur du benchmark historique Q01–Q05 : `tools/oracle_decision_benchmark.py::load_corpus`. Il ne touche ni au runtime Hermes–Qwen, ni à C2/proof, ni aux opérations/PR M02 déjà ouvertes (PR5, PR23, PR87, PR90), ni au complément holdout familial. Aucun accès Oracle, Quant, projet réel, service, modèle ou effet externe.

Base de travail : `main` HEAD `30a64a1281b82a456d6961f5c60f867a59c8fed1`.
- Source initiale : `tools/oracle_decision_benchmark.py`, blob `6abe8a60ecfc686df6a566028bf6b25f0ac90dcc`.
- Corpus lu sur main : `fixtures/oracle/decision-v1.json`, blob `066dc1bc752b514414e7741e01ac5b53cfef26fe`.
- Parseur strict réutilisé : `jarvis/model.py`, blob `7bb5dae15b35432b3efdf552f57cdeb5cb0722b4`.

## Constat

Le chargeur utilisait `json.loads` et le test `expected_index not in (0, 1, None)`.
En Python, `True == 1` et `False == 0` : les booléens pouvaient donc être acceptés comme indices. Le même piège affectait `version == 1`. Par ailleurs, le parseur JSON standard accepte les clés dupliquées (la dernière valeur gagne) et les constantes non finies par défaut.

Le corpus actuel observé sur main contient dix cas, sept SELECT et trois PARK ; aucun booléen n'a été observé dans ses indices. Le défaut concerne la robustesse face à un corpus futur ou altéré, pas une anomalie constatée dans les dix cas actuels.

## Correction minimale candidate

- Réutiliser `strict_json` déjà présent dans `jarvis.model` : refus des clés JSON dupliquées et des constantes non finies.
- Vérifier le type exact entier de `version` et de `expected_index` (booléen refusé).
- Vérifier la forme racine, la liste des dix cas, le type/identité non vide et l'unicité de chaque ID, les deux libellés de type chaîne, et `expected_index` limité à `0`, `1` ou `null`.
- Conserver `candidates_checked` et toutes les limites existantes.
- Aucun changement au corpus, aux dix réponses attendues, aux seuils 9/10, aux critères PARK/refus/latence, au modèle, au budget ou à la promotion.

## Tests

Fichier de tests ajouté : `tests/test_oracle_decision_benchmark.py`.

**Test réellement exécuté :** suite locale isolée de dix tests sur une reproduction scratch de la fonction `load_corpus` candidate et du contrat `strict_json` réutilisé ; 10/10 PASS, 0 échec, 0,008 s. Compilation locale (py_compile) du source candidat et du fichier de tests : PASS. Exécution locale de `--check-corpus` sur le scratch : `CORPUS_VALID`, 10 cas, score témoin first=3 ; aucun modèle ni endpoint appelé.
Cas couverts : fixture scratch reconstruite depuis le JSON consulté (10 cas, 7 SELECT/3 PARK ; pas une copie byte-for-byte et aucun hash canonique revendiqué), corpus synthétique valide, booléens et autres types invalides d'index, version booléenne, ID mal typé, libellé mal typé, ID dupliqué, nombre PARK incorrect, clés JSON dupliquées, constante non finie. Contrôle séparé du blob exact du corpus sur main (`066dc1bc752b514414e7741e01ac5b53cfef26fe`) : 10 cas, 7 SELECT, 3 PARK, indices tous entiers ou null, IDs uniques et deux libellés chaîne par cas.

Le fichier de test livré contient également un test qui relira le vrai corpus depuis le checkout complet. Ce test n'a pas été exécuté contre un checkout réel dans cet environnement.

**Limite de vérification :** le checkout complet du dépôt n'était pas disponible localement ; le test a porté sur la reproduction scratch de la fonction et non sur la suite complète du projet. Le fichier de test est livré pour exécution dans le checkout/CI. Aucun test Oracle, aucune inférence et aucun benchmark Q01–Q05 n'ont été exécutés.

## Identités GitHub

Branche isolée : `m02/evaluator-schema-guard-20261215`, créée depuis le HEAD main ci-dessus.
- Correctif source : commit `11865adc89f5103369f4ec6e7e8ace080a14cefd`, blob résultant `aa6275f594e97074be1a697d7cfb5945d821b072`.
- Tests : commit `1e623a333cec1d9f84d1b89da0aeeb7041b65297`, blob `747b12613ac188b75901626562ee6d31fb5784dc`.
- Reçu initial : commit `7a3f593e56a858055968a082dcd26f9b31410861` ; précision et réconciliation du test : commit `de12ed7c900b0edc7a7f3b72a957a86b5e3556aa`.
- PR [#91](https://github.com/fahimahmedb/JARVIS/pull/91), ouverte en brouillon vers `main`, HEAD `7a3f593e56a858055968a082dcd26f9b31410861`, base constatée à l'ouverture `ddeffd9bb294a153a5cc4f028665ae4c6b699a5f`. GitHub a ensuite confirmé `mergeable=true`, état `clean`. Aucun merge ni auto-merge demandé.

## Challenge et limites conservées

- Le témoin `DeterministicBackend` sélectionne toujours le premier candidat. Sur le corpus actuel, il score 3/10 ; la SFD M02 le qualifie déjà de comparaison limitée, et non de moteur de règles optimisé. Le seuil historique `correct > baseline` ne prouve donc pas une supériorité sur un bon superviseur déterministe. Aucun changement de baseline ou de seuil n'est inclus ici.
- `--release` est contrôlé au format SHA-1 de 40 caractères, mais le script ne le lie pas au HEAD réel du checkout. Aucune exécution n'a eu lieu ; avant tout futur benchmark, l'identité release/checkout doit être vérifiée par le lanceur. PARK séparé : ne pas modifier ce contrat historique dans ce lot.
- Le SHA256 du corpus est inscrit dans les métadonnées de sortie, mais n'est pas épinglé en constante dans le chargeur. Le corpus exact demeure identifiable par son blob Git et le SHA256 du run ; aucun changement de corpus ni de politique de pin n'est effectué ici.

Verdict limité : **PASS_SCOPE_M02_CORPUS_SCHEMA_MICROTESTS_ONLY**. Le correctif n'est ni fusionné ni promu. Prochaine action après livraison : exécuter le fichier de test et la suite pertinente dans un checkout complet, puis revue/intégration normale. Les blocages et admissions M02 existants restent inchangés.
