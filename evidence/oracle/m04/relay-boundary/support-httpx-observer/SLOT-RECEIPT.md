# DEV — raccord au cycle de vie du client natif Hermes (14/12/2026)

Suite distincte à #7706052564. REUSE des deux blobs support inchangés 491a05758ebc4f19562c069e194e8dfe09f4b99d / 2563f8e315e0c0a613b43b8647fee5a74453c88b ; aucun rejeu des 10 tests précédents, ni modification du canari M02, du lot M04, de C2/R4/host ou d'une branche titulaire. Base support 6da75e4858e058757eb1a717860a041727cd88f7.

## Nouveau point de consommation matériel

Hermes pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64 :
- agent/client_lifecycle.py 8c2e7ffc73af1110bd1f86433df8efc861a3fcbd L431–474, L519–550 : slot natif avec in_use, poisoned, clé, réutilisation après request_complete, client concurrent non suivi si slot occupé. Il protège la sélection de l'objet SDK, pas une preuve indépendante d'exclusivité de son HTTPX sous-jacent.
- agent/agent_runtime_helpers.py 954f178d2299a1031ec2c5863eb7ae7fb0bd34d0 L1559–1577 : si aucun http_client fourni, fabrique keepalive ; sinon le conserve. max_retries 0 en chemin par requête.
- agent/process_bootstrap.py 4dc5ebc8a5752ef19e7de12f1c3223a45e461e61 L270–323 : pour le chemin custom sync sans hooks Codex, construit un httpx.Client simple, même si les transports sous-jacents sont mutualisés ; peut aussi retourner None en erreur. Ne pas présumer fallback SDK ou sous-classe compatible. agent/codex_headers.py e547b7e6347094e57deaa9e20799c499b8f23f9d L105 et suivantes : compression/hook Codex réservé au backend officiel, pas au custom local.
- agent/chat_completion_helpers.py 98aff7f401b37987ee168a42906aec84a65e06f7 L944–953, L1000–1033 : checkout par make_client ; libération dans finally du caller. Observer seulement à l'intérieur du checkout réel, autour du dispatcher, terminer la scope/détacher AVANT libération. Ne pas mettre en place un hook permanent sur le client en cache. Pas de nouvelle sonde, client, transport, retry, verrou ou gate. Si l'exclusivité du vrai objet HTTPX n'est pas établie, dedicated=False/UNKNOWN ; ne pas déduire dedicated de l'identité de deux wrappers SDK ou de l'état in_use seul.

Canari 5a84362be76e2e9aefe8f624849fec73e9a6dd20 : ses contrôles avant envoi et refus réponse avant retour sont une autre responsabilité ; son original_send effectue également /apply-template et /tokenize sur le même client. Ne pas substituer l'observateur passif ni l'utiliser pour attester une unique requête sur cet intervalle incluant les comptages. Ce sont des lectures de source, pas un test de canari, ni un nouveau changement de contrat.

## Preuve primaire du nouveau raccord

container.exec PID960 Python3.13.5 HTTPX0.28.1, 5/5 unittest en 0.021s, exit0. Six modules exacts Git hash-object avant import, dont dispatcher et bypass extraits archivés, vrai hook served_model f1f1c31eb4f36f7b0c9068ab9d042bc251876e34. Six extraits source (reset,slot,create,lock,image, capture_request M02 1835740aaa19a6f4f6452e155aa8301b5d6da972) FNV/longueur confrontés aux contenus GitHub puis SHA256 validés avant compilation ; source M02 capture uniquement, pas de rejeu binder ou oracle. Extraits dans slot-pins.json 2ed7f3eae6336e4e9cf14672c042334e8617ab66, test 53a13744e5d634558a6e703e0b55e0283edb2def, log a0c1a43fcee712c0b541938d34c425bc0cbdc5a2, local=GitHub.

- Réutilisation du même slot : trois appels prévus, un wrapper, deux paires observées distinctes autour d'un appel sans observation, zéro hook supplémentaire résiduel, hook served_model natif conservé. Ancienne paire retenue ne change pas.
- Deux threads de fixture avec chevauchement de checkout : deux wrappers et deux HTTPX simples distincts, un POST chacun, deux paires liées à leurs requêtes, le client non suivi fermé, le slot libéré.
- Contraste matériel : si http_client fourni et identique, la logique native peut produire deux wrappers différents référençant le même HTTPX. Fixture distincte, pas incident runtime. dedicated=False préserve l'appel normal sans fabriquer de paire.
- Sous-classe de client de fixture : UNKNOWN, pas remplacement de transport ; erreur parser après envoi : propagation et libération/fermeture par chemin natif, pas retry observer ; prochain appel prévu utilise nouveau client.

Vrai HTTPX et fonctions checkout/release/capture/dispatch/served_model exactes en extraits ou modules ; construction SDK, agent, caller finally et transport explicitement doubles, hooks native observés en local. Pas de SDK réel disponible, aucun réseau/modèle/hôte/secret, pas de preuve native de dedicated, watchdog, exclusivité OS, pin indépendant, atomicité consume, T03/T04/C2/R4 ou qualification. Reproduction locale depuis ce dossier : python -B test_native_slot_observation.py avec HTTPX 0.28.1. Aucune installation ou téléchargement nécessaire dans l'environnement testé.

Décision : NO_CHANGE_REQUIRED pour l'observateur sur ce cycle de vie prouvé en DEV, REUSE au point déjà admis ; la contrainte dedicated porte sur le vrai objet et la portée du checkout, et non le wrapper ou un transport mutualisé. M02/M04 arbitres de leur raccord réel, M06 conserve évaluateur indépendant. Aucun effet partagé, nouveau droit/coût, main/ETAT, branche titulaire, merge/activation. Lot support libéré.
