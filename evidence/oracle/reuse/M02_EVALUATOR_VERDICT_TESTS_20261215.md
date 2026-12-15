# M02 DEV — robustesse du chargeur et du calculateur de verdict Q01–Q05 (15/12/2026)

Statut : **DEV CANDIDAT / PR #92 EN BROUILLON / NON FUSIONNÉ / AUCUNE QUALIFICATION DU MODÈLE**.

## Périmètre

Lot limité à l'évaluateur historique synthétique Q01–Q05 :
- garde de schéma dans `tools/oracle_decision_benchmark.py::load_corpus` ;
- couverture déterministe de `tools/oracle_decision_benchmark.py::summarize`.

Aucun changement au runtime Hermes–Qwen, au transport, au comptage natif, à C2/proof, aux opérations M02 en attente (PR5, PR23, PR87, PR90) ou au holdout familial. Aucun accès Oracle/Quant, aucun modèle, aucune inférence, aucun service, aucun projet réel ni effet externe.

## Base et objets exacts

- Base `main` au moment de création : `21bea668bde75ae85fdb42f1de5b0aac32fff471`.
- Source initiale `tools/oracle_decision_benchmark.py` : blob `6abe8a60ecfc686df6a566028bf6b25f0ac90dcc`.
- Corpus `fixtures/oracle/decision-v1.json` : blob `066dc1bc752b514414e7741e01ac5b53cfef26fe`.
- Parseur strict réutilisé `jarvis/model.py` : blob `7bb5dae15b35432b3efdf552f57cdeb5cb0722b4`.
- Source candidate reprise sans changement depuis la PR #91 : validation stricte de la racine, version exacte, liste de dix cas, IDs uniques non vides, deux libellés chaîne, index entier exact (booléen refusé), parseur strict contre clés dupliquées et constantes non finies.

## Lacune de test identifiée

La stratégie M02 `docs/oracle/m02/04_STRATEGIE_TESTS.md` exige le contrôle déterministe du verdict pour PASS, faux choix sur PARK, refus, score insuffisant, latence et exécution incomplète. Le fichier précédent couvrait le schéma mais pas ces branches de `summarize()`.

## Correction minimale

Aucun changement au code de production de l'évaluateur ni aux critères gelés. Ajout de sept tests unitaires ciblés couvrant :
1. frontière nominale exacte : 9/10, médiane 30,000 s, baseline 3 → PASS ;
2. sélection erronée sur PARK → BLOCK ;
3. refus de transport/sortie → BLOCK ;
4. score 8/10 → BLOCK ;
5. médiane 30,001 s → BLOCK ;
6. seulement 9 cas exécutés → BLOCK ;
7. égalité avec la baseline déterministe → BLOCK.

Les dix tests de schéma antérieurs sont conservés. Total attendu : 17 tests unitaires ciblés. Le test de frontière 9/10 vérifie que le seuil n'a pas été déplacé ; le test 30,001 s vérifie la limite stricte de latence.

## Corpus observé en lecture seule

Le blob exact `066dc1bc752b514414e7741e01ac5b53cfef26fe` a été inspecté : version 1, dix cas, sept SELECT, trois PARK, indices entiers ou null, IDs uniques et deux libellés chaîne par cas. Aucun défaut de schéma observé dans le corpus gelé actuel. Le défaut corrigé concerne les entrées altérées/futures, pas une anomalie présente dans les dix cas actuels.

## Tests

À renseigner après exécution du test ciblé sur le snapshot exact de cette branche. Aucun test Oracle, aucune inférence, aucun benchmark Q01–Q05 et aucune suite complète du projet ne sont présumés.

## Limites / challenge

- Le témoin historique `DeterministicBackend` choisit toujours le premier candidat ; score constaté 3/10. La SFD le qualifie de comparaison limitée, pas de moteur de règles optimisé. Le seuil historique `correct > baseline` est conservé sans revendication de supériorité face à une baseline forte.
- Le paramètre `--release` accepte un SHA au format 40 caractères mais ne le lie pas au HEAD réel du checkout. Aucun benchmark n'est exécuté ; ce point reste PARK séparé.
- Les sept nouveaux tests vérifient le calcul de verdict à partir de lignes synthétiques, pas le transport, le modèle, la capture native ni l'intégrité de la machine.
- Pas de revue indépendante revendiquée ; PR laissée en brouillon.

## Identités GitHub

Branche isolée : `m02/evaluator-verdict-tests-20261215`, créée depuis `21bea668bde75ae85fdb42f1de5b0aac32fff471`.
Le reçu et les tests seront finalisés avec les SHA des commits exacts de cette branche avant livraison.

Verdict limité visé : **PASS_SCOPE_M02_EVALUATOR_SCHEMA_AND_SUMMARY_TESTS_ONLY** après exécution effective ; sinon conserver UNKNOWN. Le code n'est ni fusionné ni promu. C2/proof, INT01–INT07, admissions, STOP et critères de qualification restent inchangés.
