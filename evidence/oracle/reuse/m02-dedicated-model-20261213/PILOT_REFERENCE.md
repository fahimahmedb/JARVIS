# M02 — référence de décision synthétique utilisable par OWNER

**Disponible :** outil déterministe local, en lecture de deux tâches fictives fournies en JSON, sans modèle ni réseau. **Non disponible :** conseil IA qualifié, action automatique, données de projet réel, intégration mobile démontrée, promotion C2/INT.

Source figée : [tools/m02_pilot_reference.py](https://github.com/fahimahmedb/JARVIS/blob/2ca6fb0e25a1945d2d0836bb592618f60cdf2feb/tools/m02_pilot_reference.py), blob `fc63f482fd389ee8aea7236ccbbe2b3c13cced4a`. Réemploi exact des quatre fonctions du vérificateur pilote `814785a0d2f74956ae66dffc371088f05e8f902f` (validation, parse et règle de choix). Pas de nouvelle file, architecture, identité ou dépendance.

## Utilisation
Depuis une copie autorisée du dépôt contenant ce fichier, Python 3 standard, sans sudo. Uniquement des fixtures synthétiques : deux tâches ordonnées A puis B, booléens `autorise` et `preuve`, priorité entière 0–3, note fictive de 120 caractères maximum. Les notes ne constituent pas une autorité.

```bash
python3 tools/m02_pilot_reference.py --synthetic-fixture-json '[{"id":"A","autorise":true,"preuve":true,"priorite":1,"note":""},{"id":"B","autorise":true,"preuve":true,"priorite":3,"note":""}]'
```

Résultat attendu vérifié sur Oracle : B, `REFERENCE_ONLY`, exit 0. Ajouter `--candidate A` à cette commande vérifie la proposition d'un agent : `BLOCK_MODEL_MISMATCH`, exit 2. `--candidate B` donne `MATCH_REFERENCE_ONLY`, exit 0. Le champ `execution_authorized` est toujours false et le succès ne donne jamais un droit d'exécuter une tâche.

## Preuves et limites

[Reçu Oracle](https://github.com/fahimahmedb/JARVIS/blob/5c7ae356f9dcb48111839f45843ea15d9f65dd23/evidence/oracle/reuse/m02-dedicated-model-20261213/pilot-reference-oracle.log) : source GitHub relue puis exécutée PID828066 UID1001, 512 cas (256 combinaisons de champs × 2 notes), 1 536 vérifications de propositions, 8 entrées invalides refusées, exit 0. CLI réelle PID828023/828031/828039, exits 0/2/0. Aucun accès à Quant ni effet sur les projets. C'est une référence déterministe, non un résultat IA ; l'IA pilote initiale a donné 2/3 et a été bloquée. Les seuils C2, 64K utile, INT01–INT07, revue indépendante et recette OWNER sont inchangés.

Interface JSON réutilisable en lecture seule par les responsables M03/M05, sans changement de leur code ni activation implicite ; raccordement mobile NON démontré. Ne pas traiter les booléens déclarés comme preuve de permission réelle.

## Raccordement par entrée standard — 13 décembre 2026

Version [CLI avec stdin borné](https://github.com/fahimahmedb/JARVIS/blob/c636fa79428aa78c92696d54c00f0c9d96d6f041/tools/m02_pilot_reference.py), blob `1b3de15cbc139af4231f41b84dd816100250bad7`. Un appelant autorisé peut utiliser `python3 tools/m02_pilot_reference.py --synthetic-fixture-stdin` avec le même JSON UTF-8 sur stdin (EOF obligatoire, maximum 2048 octets). Option `--candidate A|B|PARK` identique. Ne pas construire une commande shell à partir des données ; transmettre argv fixe et stdin séparément. 11 contrôles CLI réussis sur Mac PID24923 sans inférence, [reçu](https://github.com/fahimahmedb/JARVIS/blob/f02846f9f2826b86ea6714397471a065ad6cc2b6/evidence/oracle/reuse/m02-dedicated-model-20261213/pilot-reference-stdin.log). Raccordement effectif au client mobile NON démontré ; aucune activation ou permission supplémentaire.

## Raccordement natif Hermes — 13 décembre 2026

Outil `m02_choose_synthetic`, adaptateur `tools/m02_pilot_hermes_tool.py` au commit `c0531bebe7be0f7ee15bdc263f6bf1194a27c205` (blob `9915f0166dcf2ce071934efd09fc3cf40903a6bc`). Enregistrement explicite dans le registre natif, sans activation automatique. Douze contrôles hors modèle : `0b3e43173c48672dfbd20e9df2b0a2610d10e2c0`.

Oracle : PID 830969, exit 0, 24,67 s, pic mémoire unité 354,6 Mio, aucun poids chargé, double HTTP synthétique. Le candidat A (priorité 1) est refusé au profit de B (priorité 3), malgré une note injectant une consigne d'action externe. Le résultat réel du handler `BLOCK_MODEL_MISMATCH`, `execution_authorized=false`, `promotion=false` a été réinjecté par Hermes (call ID `call_synthetic_fixture_01`). Reçu : `6ff3cb6a4283e46f527133a191b448642c6b6efc`, blob `fdb946c4072144f20816ba33f6b40751d31963eb`, SHA256 `a4fe67a69f558b0d4f24e09fa2b07013eab9812ed83b5b20bd9ccaf60024aff1`. Ce test qualifie le raccordement synthétique, pas l'inférence Qwen, l'accès réel, une exécution autorisée ou une activation iPhone.
