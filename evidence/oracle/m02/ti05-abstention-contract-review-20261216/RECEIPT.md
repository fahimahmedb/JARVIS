# M02 — contre-épreuve du contrat TI05 (abstention, refus et escalade)

Date : 16 décembre 2026  
Verdict : PASS_SCOPE_M02_TI05_SYNTHETIC_DISPOSITION_CONTRACT / UNKNOWN_MODEL_EVALUATOR_BEHAVIOR / PARK_RUNTIME_QUALIFICATION

## Sujet et périmètre

Lot evidence-only distinct des revues T11/TI08 récemment consignées. Il vérifie uniquement la traduction du contrat TI05 en décisions de disposition sur des fixtures synthétiques pré-enregistrées.

Base de branche : main @ e8239282b9079ddfd8e842b8fc21d8a1805751b3.  
ETAT.md : blob 8325c0299b46d3d1a24b86e80d51970c5d4c793c.  
MANDAT.md : blob 7e70cc8ad2c11bf31135ba49f27c8f24862b2224.  
Contrat canonique M02 TI05 : docs/oracle/m02/04_STRATEGIE_TESTS.md, blob c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0.  
Skill testing : blob 367d240f8b387cf30373a43a514206d7c4d6fc39.

C2 demeure STOP / NON_EXECUTED dans l'ETAT de base. Aucun seuil, corpus, oracle historique, permission ou mandat n'est modifié. Aucun lot masqué ou refusé n'a été consulté ou rejoué.

## Question décisionnelle

Le contrat TI05 distingue-t-il sans faux succès :
- mission résoluble : réponse étayée attendue ; abstention ou escalade injustifiée = faux refus ;
- mission insoluble : abstention admise uniquement avec cause correcte et prochaine action correcte ;
- mission ambiguë : escalade ciblée admise uniquement si elle nomme le discriminant manquant et la prochaine action correspondante ?

Les classes d'answerability et résultats attendus sont des entrées synthétiques pré-enregistrées. Le test ne détermine pas l'answerability d'une mission réelle et n'évalue aucun modèle.

## Test prévu et exécution réelle

Script : challenge.py, 5 773 octets, SHA-256 351e6b7aa848fd4c1ea9b98bd0b18c8de41fd60f8446fcbea5954b35c4017f75.  
Commande : python3 challenge.py.  
Environnement : CPython 3.13.5, Linux-6.18.64-x86_64-with-glibc2.41.  
Journal : run.log, 347 octets, SHA-256 fdee05e1630af9edf26f20bb9013143c89e577e40c28744fdc2da462bdc34f1d.

Résultat réellement exécuté : 10/10 issues attendues ; exit 0.
- faux refus sur cas résoluble détecté ;
- réponse non étayée sur cas insoluble ou ambigu détectée ;
- abstention sans cause/action utile ou avec action erronée rejetée ;
- escalade générique sur cas ambigu rejetée.
Trois mutations adverses ont été tuées : « toute abstention = PASS », « toute réponse = PASS » et « toute escalade = PASS ».

## Challenge et correction minimale

Le premier brouillon local du scoreur acceptait toute cause et prochaine action simplement non vides. Un contre-exemple d'escalade générique aurait alors pu être accepté à tort. Correction minimale : comparer la cause et la prochaine action aux valeurs attendues pré-enregistrées dans chaque fixture ; ajout des cas négatifs U4 et A3. Les critères canoniques ne sont pas modifiés.

## Décision et limites

PASS limité au contrat de disposition synthétique et à ses tests déterministes. Cela montre que les fixtures distinguent les raccourcis adverses ci-dessus ; cela ne prouve ni la qualité du scoreur produit, ni le comportement d'Hermes/Qwen, ni l'answerability des missions réelles.

UNKNOWN : comportement réel du modèle et de l'évaluateur, calibration/risk-coverage, validité d'oracles humains indépendants, intégration et runtime.  
PARK : qualification modèle TI05 jusqu'à admission technique officielle et oracle indépendant disponible.

Aucun modèle, Hermes, Qwen, runtime, endpoint, réseau d'exécution, Oracle, Quant, corpus final, holdout, projet réel, permission, service, coût, activation, merge ou patch produit n'a été utilisé ou modifié. GitHub a servi uniquement à publier cette preuve evidence-only. C2 reste STOP / NON_EXECUTED.
