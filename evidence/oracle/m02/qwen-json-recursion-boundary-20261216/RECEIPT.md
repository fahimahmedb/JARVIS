# M02 — contre-épreuve de récursion JSON profonde du candidat PR95

Date : 16 décembre 2026  
Statut : PASS_SCOPE_M02_DEEP_JSON_RECURSION_REPRODUCTION / PASS_SCOPE_M02_STRUCTURED_BLOCK_SCRATCH_GUARD / FINDING_PR95_UNCAUGHT_RECURSION_ERROR / PARK_PR95_SOURCE_PATCH_PENDING

## Sujet et périmètre

Contre-épreuve indépendante du candidat de contrôle Qwen de PR95, après les gardes de forme ajoutées pour /v1/models et /slots. Le test vise un chemin différent : la profondeur d'imbrication d'un document JSON reçu par le contrôle.

- PR : https://github.com/fahimahmedb/JARVIS/pull/95 — observée OPEN/DRAFT.
- Pin source relu : commit cceaeacef4a6301d78befe49fd2704f9136dd24f.
- tools/qwen_tool_gate.py : blob Git 91402a43d730c80a4c4a4aa6f157898a72b75329, 7 224 octets, SHA-256 a31fb970b3429d0b8893ef1024c9959c9d01d959cdba79b28525b88b87adc50d.
- La source épinglée contient déjà les gardes MODEL_LIST_SHAPE et SLOT_ENTRY. Elle conserve cependant l'exception de run() sans RecursionError.
- Reviews et threads inline de PR95 : tableaux vides à l'observation. Aucun reviewer distinct n'est démontré.

## Contre-exemple

Le faux serveur HTTP loopback renvoie uniquement /v1/models avec un document JSON syntaxiquement valide, contenant 10 000 tableaux imbriqués dans un champ sans usage métier.

- Taille du corps : 20 047 octets, sous la limite de réponse existante de 1 MiB.
- SHA-256 du corps : e8c9e768531e8a1fa438b6345469dbfbccfb835c71c879340616d40f324a62a8.
- Aucun appel /slots ni POST de complétion n'est reçu.

## Résultat effectivement exécuté

Environnement : CPython 3.13.5, Linux. Commande et sortie conservées dans probe.log.

**RED — source PR95 exacte :**
- json.loads lève RecursionError: maximum recursion depth exceeded while decoding a JSON array from a unicode string.
- L'exception échappe au tuple d'exceptions géré par run().
- Le fichier de sortie est créé mais reste vide (0 octet) ; aucun verdict structuré BLOCK_QWEN_TOOL_CANARY n'est écrit.
- Seule requête observée : GET /v1/models.

**GREEN — correction scratch uniquement :**
- Changement d'une seule entrée dans le tuple d'exceptions de run() : ajout de RecursionError.
- La même fixture retourne exit code 2 et un JSONL de 165 octets avec BLOCK_QWEN_TOOL_CANARY.
- Aucune requête supplémentaire ; seul GET /v1/models.
- Assertions : PASS 2/2. Le fichier scratch corrigé passe py_compile.

## Artefacts et identités

- Probe : qwen_pr95_deep_json_recursion_probe.py, blob ca9f843bc6280192a219818756e4a1862eeff802, SHA-256 f480d3205d824aacf76e3da2238742736f09950d5a5e98b60589af7aab161744.
- Journal : probe.log, blob 5072da6bbe40209e60197fb2f1743c87eb13041c, SHA-256 4b83fa77f3ca4d15ac991f8f2cec4a7fb1d56b3a16cc0d03f4534b3edf8f8dfb.
- Le probe exige le blob exact du candidat PR95 avant de lancer les tests ; il n'importe aucun code externe et ne contacte que le serveur local loopback.

## Décision

Le correctif PR95 pour les formes non-objet de /v1/models et /slots ne couvre pas la profondeur de récursion du parseur. Un JSON sous la limite de taille peut donc provoquer une sortie non structurée plutôt qu'un verdict BLOCK.

Correction minimale candidate : inclure RecursionError dans le tuple fail-closed déjà géré par run() (ou convertir cette exception en Block au niveau de strict_json). Le test confirme le comportement du premier choix ; aucune correction n'a été appliquée au code PR95 ni à main.

PARK_PR95_SOURCE_PATCH_PENDING : ne pas promouvoir le candidat avant traitement et vérification de ce cas, sans confondre ce test de contrôle local avec une qualification Qwen/Hermes.


## Contrôle positif de l'adaptateur Hermes synthétique

Addendum [HERMES_ADAPTER_CONTROL_ADDENDUM.md](HERMES_ADAPTER_CONTROL_ADDENDUM.md), commit `0ef186acd26d349405ce0f9764bf5ed8120eb28b`, blob `de8aeb7537040695246fa93560d8fff86946ee2d`, et artefacts `hermes_adapter_control.py` / `hermes_adapter_control.log`. Les sources exactes M02 (référence blob `1b3de15cbc139af4231f41b84dd816100250bad7`, adaptateur blob `9915f0166dcf2ce071934efd09fc3cf40903a6bc)) ont été testées directement : le chemin nominal reste MATCH_REFERENCE_ONLY sans autorité ; une entrée avec 10 000 niveaux est capturée par `handle()` et retourne BLOCK_INVALID_INPUT. 2/2 assertions PASS. Cela borne le finding à PR95 ; NO_CHANGE_REQUIRED pour l'adaptateur synthétique sur ce point. Ce contrôle n'implique ni registre Hermes natif ni runtime.

## Limites et non-actions

- Fixture synthétique servie par HTTP loopback uniquement ; aucune connexion externe.
- Aucun modèle, Hermes, Qwen, Oracle, Quant, service, runtime, corpus réel ou projet réel lancé/consulté.
- Aucun test C2, aucun accès refusé ou masqué, aucun STOP modifié.
- Aucun code produit, PR95, seuil, permission, service, coût, activation ou admission modifié.
- Le test ne démontre ni comportement d'un fournisseur réel ni impact de production ; il démontre uniquement une exception non gérée dans le candidat exact épinglé.
