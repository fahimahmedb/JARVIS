# M01R — correctif préparé, recette Oracle requise
Code/tests 10809821034f3b0b0d5aa54b3563555ab3b00bef. PID 79905 RED : 3 tests, 1 failure, 2 errors. PID 79996 GREEN : 3/3 tests de contrat court et arrêt sur refus. PID 80046 : 11/11 tests transport historiques, wall timeout inclus. Serveur factice local ; aucune inférence réelle nouvelle.
Cause observée : INVALID_PROPOSAL_FIELDS ; payload exact de réponse initiale UNKNOWN. Hypothèse de réparation : reprendre schéma contraint, effort low et seed historique, avec choix courts et validation stricte. Aucune preuve que b11742 émettra effectivement ce format avant recette Oracle.
Le script oracle_m01_repair.sh réutilise le reçu RED antérieur, vérifie état courant, requalifie la release modifiée sur ARM puis exécute M01R une fois ; arrêt au premier refus, benchmark gelé M02 seulement si PASS. Pas de service permanent. Aucune exécution Oracle par l'agent.
- local-green.log: SHA256 32a92063af8ec6a087f9a8efe6c61bab497c9933cf22747bcf62c5aeee70cde8
- local-model-regression.log: SHA256 781c45ad0f0a352cff49d879805cce6ee09df0aa359d9467cc2214372dc32e03
- local-red.log: SHA256 5e93bb5085c8ff4ed375cb23ce8d483a6bd9391c421cd0ccc5be61e79ab31bd6
