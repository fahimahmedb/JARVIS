# M01 — état partiel de la recette Oracle
2026-12-12 13:21:28 UTC. Release dc8309a14c21968cbd645cd1a080ffbfe6e7a050, dossier /home/ubuntu/jarvis-stage.Xoc7PRW7.
Source primaire : sortie terminal SSH fournie par OWNER, non récupérée directement par l'agent.
SSH ubuntu établi, ADMIN_OK, aarch64, 2 CPU, 8.5 GiB RAM disponible sur 11 GiB affichés, 0 swap, 29 G disponibles sur /, Python 3.12.3. Service quant-local-model actif, timer quant-research-worker-v2 actif avant recette ; workers inactive/dead lors de l'inventaire. Volume quant_data monté.
MODEL_PID=790 LOOPBACK_PORT=8080
MODEL_HTTP_PASS ['gpt-oss-10.2b-q4-k-m']
Le script de recette (blob 35697c2cf5fc9790af9027d8b5b4eba3f239aa81) est réellement lancé. Ces lignes établissent présence, port loopback lié au PID et réponse HTTP. Aucun résultat de SHA256, tests ARM, inférence, quatre reçus, retour du timer ou STAGE_EXIT fourni à ce point. PID SSH Mac 77982 observé encore présent (PID de contrôle 78259) ; cela ne prouve pas quelle instruction distante tourne. Ne pas relancer, interrompre ou compter une recette réussie sans résultat terminal.
Prochaine preuve : sortie STAGE_EXIT et logs M01. Si gate échoue : réparer l'erreur précise avant bascule. Aucun service JARVIS H24 activé.
