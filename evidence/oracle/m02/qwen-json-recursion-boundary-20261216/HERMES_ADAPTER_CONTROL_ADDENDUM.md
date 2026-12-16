# Addendum — contrôle positif de l'adaptateur Hermes synthétique M02

Date : 16 décembre 2026  
Statut : PASS_SCOPE_M02_HERMES_ADAPTER_RECURSION_CONTROL / NO_CHANGE_REQUIRED_HERMES_ADAPTER

## Question

Vérifier si le finding de récursion non gérée observé dans le candidat Qwen PR95 est également présent dans l'adaptateur synthétique Hermes M02. Il s'agit d'un contrôle positif/contrepoint ciblé, pas d'une qualification Hermes native.

## Pins source exacts

- tools/m02_pilot_reference.py : blob Git 1b3de15cbc139af4231f41b84dd816100250bad7, SHA-256 7bf6e6bd3f5312d2b9ec4da91c8058b9a6328ff1c5776a2b12838046aaf4ea0e.
- tools/m02_pilot_hermes_tool.py : blob Git 9915f0166dcf2ce071934efd09fc3cf40903a6bc, SHA-256 19600c1080bf05ad2ccc9a78aafd127de7c66cae4bd68dd1dbe9b57d6fa387e4.

## Test exécuté

CPython 3.13.5. Le script importe les deux sources exactes, vérifie leurs Git blob SHA, exécute py_compile puis deux contrôles directs de handle(args).

1. Entrée nominale synthétique A/B avec candidat B : decision B, MATCH_REFERENCE_ONLY, execution_authorized=false, promotion=false.
2. Entrée invalide dont le champ note contient 10 000 niveaux de listes : l'appel json.dumps lève RecursionError, déjà capturée par handle ; sortie BLOCK_INVALID_INPUT, execution_authorized=false, promotion=false.

Assertions : PASS 2/2.

## Artefacts

- Script hermes_adapter_control.py, blob 058a165a90244a3bb7e5cc071f06629a50cde15, SHA-256 d7e8b87df919f956ae5c6bb6a298120ed8314f875cc92491308b1aedd43011d5.
- Journal hermes_adapter_control.log, blob 16241acbc0bee3c3cc771263dd7d96ec8195eaa5, SHA-256 c4f70517b09096a572a28b0a87b96cb657d06b4686d3163613683e7ce83ef1fd.

## Conclusion et limites

Le finding RecursionError reste localisé au contrôle Qwen PR95 : son tuple d'exceptions de run() n'inclut pas RecursionError, alors que handle() de l'adaptateur Hermes synthétique la capture déjà. NO_CHANGE_REQUIRED pour l'adaptateur M02 sur ce point.

Le test appelle directement une fonction Python, pas le registre Hermes natif, le dispatch, le modèle ou le runtime. Aucun Hermes/Qwen, réseau, Oracle, Quant, C2, STOP, permission, service ou projet réel n'a été exécuté, consulté ou modifié.
