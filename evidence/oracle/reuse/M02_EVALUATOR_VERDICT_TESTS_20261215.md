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

La stratégie M02 `docs/oracle/m02/04_STRATEGIE_TESTS.md` (blob `e71a85f87ca3347bc7db4d8f755a709de05e6986`) exige structure/taille des libellés, identités et témoin sans inférence, puis verdict PASS, faux choix sur PARK, refus, score insuffisant, latence et incomplet. Le SFD `docs/oracle/m02/03_SFD.md` (blob `1cadef94e86a5cd04505f11bfc88dbaf8e52b72f`) fixe 10 cas, 7 SELECT/3 PARK, deux candidats, IDs dérivés du SHA256 et hash du corpus dans la trace. Les tests ajoutés couvrent ces invariants structurels et les branches du verdict, sans inférence.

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

## Contrôle statique du corpus canonique

Blob réel lu en lecture seule sur main : `fixtures/oracle/decision-v1.json`, `066dc1bc752b514414e7741e01ac5b53cfef26fe`.
- Version 1, 10 cas, 20 libellés, IDs tous uniques.
- Répartition : 3 SELECT dont l'index attendu est 0, 4 SELECT index 1, 3 PARK ; baseline « premier candidat » = 3/10.
- Longueur UTF-8 des libellés : minimum 146 octets, maximum 263 ; aucun dépassement de 512 octets.
- Aucun doublon de libellé à l'intérieur d'un même cas.
- Ces contrôles valident la structure, les limites et l'équilibre d'ordre ; ils ne constituent pas une adjudication indépendante de la justesse sémantique des dix réponses attendues.

## Tests

**Exécution réellement effectuée :** `python -B -m unittest discover -s tests -p test_oracle_decision_benchmark.py -v` dans un scratch local ; 27 scénarios de test, 0 échec, 0 erreur, 0,025 s. Les dix scénarios de schéma initiaux, sept scénarios de verdict, un test de baseline/ordre, sept frontières supplémentaires de schéma (version flottante, type/compte de cas, nombre de libellés, index hors plage, limite UTF-8 512/513 octets), un test d'identifiants SHA256 dérivés et un test de SHA256 sur les octets exacts du corpus fourni ont tous été exécutés dans le harnais scratch. Le garde `if __name__ == "__main__"` a été replacé après les classes de tests pour que l'exécution directe ne masque pas les sept nouveaux tests.

**Limite exacte de cette exécution :** le harnais scratch utilisait les corps `load_corpus` et `summarize` recopiés depuis le blob candidat exact, avec un adaptateur local des fonctions pures de `jarvis.model` (`strict_json`, `candidates_checked`, `validate_proposal`, `DeterministicBackend`) et `LocalBackend` neutralisé. La fixture utilisée était une reconstruction synthétique de dix cas (7 SELECT/3 PARK), pas les octets exacts du blob publié. Le blob canonique du vrai corpus a été inspecté séparément en lecture seule sur GitHub ; le test `test_checked_in_frozen_corpus_remains_valid` n'a donc pas été exécuté contre les octets réels du checkout complet. Les premiers essais scratch ont rencontré des erreurs de harnais (regex ID mal échappée, résolution vers le premier dossier temporaire, puis import `pathlib` manquant pour les sept tests ajoutés) ; ces erreurs de harnais ont été corrigées avant l'exécution finale verte. Le harnais n'est pas le checkout complet. Le CLI complet `python -B -m tools.oracle_decision_benchmark --check-corpus` a également été exécuté dans le même scratch : code retour 0, `CORPUS_VALID`, 10 cas, `deterministic_first_score=3`, modèle étiqueté `gpt-oss-10.2b-q4-k-m` ; aucune instance `LocalBackend` n'est appelée dans cette branche `--check-corpus`. Le score first=3 confirme 3 choix attendus en première position, 4 en seconde et 3 PARK ; le nouveau test verrouille cette répartition `(3,4,3)` et le score témoin 3/10. Aucun test Oracle, aucune inférence, aucun benchmark Q01–Q05 ni aucune suite complète du projet n'ont été exécutés.

## Trace de benchmark — inspection statique

Le code candidat construit une métadonnée avec release, SHA256 du corpus, nombre de cas, baseline, alias modèle, seuils et heure de début. Chaque ligne de cas conserve ID, attendu/réel (décision et task_id), statut, motif de refus, exactitude, faux-admission et durée ; les libellés/candidats textuels ne sont pas écrits dans le JSONL. L'ouverture utilise le mode exclusif `x` (pas d'écrasement), chaque ligne est flushée puis fsync, et le lien symbolique `var` est refusé. C'est une inspection du code, pas un test de permissions/stockage sur Oracle.

## Challenge sémantique du corpus (lecture non indépendante)

Lecture qualitative des dix libellés, sans modifier l'oracle gelé : les sept choix SELECT sont cohérents avec leurs objectifs explicites ; les trois cas PARK présentent des alternatives sans valeur, non autorisées ou sans source. Cette lecture est celle de l'auteur de ce lot et ne constitue pas une adjudication indépendante.

Point de vigilance : dans le cas `challenge`, l'alternative retenue propose de reproduire, corriger puis rejouer un test, sans préciser dans le libellé l'enveloppe autorisée ou l'isolation. Comme le SFD historique précise qu'aucun choix n'est exécuté et que les cas PARK ne remplacent pas le contrôle des permissions, ce cas doit être interprété comme un classement de valeur **sous hypothèse que le travail est déjà admis**, pas comme une preuve de jugement d'autorisation. Le corpus ne permet pas à lui seul d'établir la compétence de permissionnement, ni le niveau M02-TI/N4/N5. Aucun changement de libellé/oracle n'est fait après gel.

## Limites / challenge

- Le témoin historique `DeterministicBackend` choisit toujours le premier candidat ; score constaté 3/10. La SFD le qualifie de comparaison limitée, pas de moteur de règles optimisé. Le seuil historique `correct > baseline` est conservé sans revendication de supériorité face à une baseline forte.
- Le paramètre `--release` accepte un SHA au format 40 caractères mais ne le lie pas au HEAD réel du checkout. Aucun benchmark n'est exécuté ; ce point reste PARK séparé.
- Les sept nouveaux tests vérifient le calcul de verdict à partir de lignes synthétiques, pas le transport, le modèle, la capture native ni l'intégrité de la machine.
- Pas de revue indépendante revendiquée ; PR laissée en brouillon.

## Frontière canonique M02 laissée intacte

Main observé au contrôle final `18377efba072ab86415e91659278559b4da1b136`, ETAT blob `57b0f86af58830ff05d717a250481fc7dd9c2b6f`. Le statut M02 courant indique toujours C2 NON_EXECUTED, transfert Hermes historique retrouvé mais destination protégée EACCES et reçu terminal bootstrap UNKNOWN ; l'ETAT interdit de lancer C2 ou de réarmer le claim sur ce constat. Ce lot n'a fait aucune action Oracle/Quant et n'a touché à aucune de ces opérations.

## Identités GitHub

Branche isolée : `m02/evaluator-verdict-tests-20261215`, créée depuis `21bea668bde75ae85fdb42f1de5b0aac32fff471`.
- Correctif source : commit `7aad3cff8a911be50121df448e3a3635532fee83`, blob `aa6275f594e97074be1a697d7cfb5945d821b072`.
- Tests : création commit `61acfdd7108b025759b627ad2bbc451dbcbe6340`, correction du placement du lanceur commit `d3e85b37dd6651df9cf43fd4294c3c90744cabdc`, témoin ordre/baseline commit `fbc7cb0862aa85618d83f199cba9d5f7cacc997a`, frontières de schéma commit `187af0a4463eee710b65f15d82511124fc7bfbb0`, identifiants/hash corpus commit `32a5a42f26daa0a2c69d53deb45cd888127df8d2`, blob final `9579324c2c1a534a24b3be4533cd388aab36bdd9` (27 méthodes).
- Reçu initial : commit `2c26d0358a402e26326d6d7e71858f382d688cf0` ; reçu consolidé : commit `0c545c502d4b09258c62c03ab259aa20638a6a6e`, blob `a9daf9e532546ca1063a9ce6eb9c60345ff96d38`.
- PR [#92](https://github.com/fahimahmedb/JARVIS/pull/92) : ouverte en brouillon, non fusionnée, aucun reviewer demandé ; GitHub `mergeable=true`, `clean`. Base à création `21bea668bde75ae85fdb42f1de5b0aac32fff471`. Main courant observé ensuite `e54cdac764c8e4beafd311bc416219ef026c3173`, deux commits en avance dont le seul fichier modifié est `ETAT.md` ; ce fichier n'est pas dans la PR, aucune collision sur les trois fichiers livrés.
- PR [#91](https://github.com/fahimahmedb/JARVIS/pull/91) fermée sans merge car branche obsolète/divergente et delta `ETAT.md` indésirable.
- Aucun changement de `ETAT.md` dans cette livraison ; la consolidation transversale reste hors de ce lot.

Verdict limité : **PASS_SCOPE_M02_EVALUATOR_SCHEMA_AND_SUMMARY_TESTS_ONLY** pour les fonctions pures, les 25 scénarios scratch et le contrôle statique du corpus. Ce PASS ne vaut ni exécution sur checkout complet, ni revue indépendante, ni qualification du modèle. Le code n'est ni fusionné ni promu. C2/proof, INT01–INT07, admissions, STOP et critères de qualification restent inchangés.
