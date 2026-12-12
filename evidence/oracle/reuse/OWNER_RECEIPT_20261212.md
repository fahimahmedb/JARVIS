# Réconciliation du journal OWNER — 2026-12-12
Source : Markdown collé(20261212-144728).md, transcript fourni par OWNER ; pas de récupération directe des logs serveur.
## M01R/M02 historique
Release 3da3ac35dffd400ed36c55d3bd1c7d909ca325df, stage /home/ubuntu/jarvis-stage.1OGijxHW. Lignes 323–375 : 87 tests ARM en 17.606s, 4 propositions valides, 4 tâches vérifiées, PASS_M01R_REAL_MODEL_SYNTHETIC_PIPELINE, PASS_M01R_NO_DUPLICATE_OR_INFERENCE, M01R_PASS_NO_ACTIVATION. Durées appels 35.071, 22.249, 29.541, 21.288 s. Hashes annoncés des logs et sorties (non recalculés indépendamment) :
- m01r-arm-tests.log : 4181076147be71d2d1b5f480b5381bc55c53133adee3b2a44c71614950b24053
- m01r-model-run.json : a05472e42148b48bcdd715078a7fbc0025445e6d9e8f61cd7e93bcc4764512fb
- m01r-model-traces.log : 09dd1ba4fb8df05e93a0c16f42c9bedefab67eff4c43066125e5f7c0971259da
- m01r-model-status.json : 77d02fdef79f2455874bbbee4b28c6d5fe8edd7652fcfa6556fd95b015379333
- m01r-repeat.json : f2607f9619915babca2b356221e3be983724802347a338eba7025f2981a63d9a
Lignes 377–401 : M02 BLOCK, corpus 861e575f48a39c7c0f3ccfb80086e02328107539f44fa646c97ec809b6c87267, 6 corrects/8 exécutés sur 10, 1 fausse admission, 0 sortie invalide, médiane 45.4515s (>30), arrêt anticipé, timer Quant restauré, M01R_M02_EXIT=2. GPT-OSS non admissible comme superviseur selon seuils gelés. Ne pas rejouer ce corpus ni installer le M03 dédié ; canari transport seulement.
## Nouvelle voie Hermes/Qwen
Lignes 403–587 : paquet a35ddf6ae790668892deb00595b291df82060a53 transféré et SHA256SUMS tous OK, préflight Oracle 2026-12-12T14:47:06Z : aarch64, 2 CPU, 8.4 GiB disponibles, 29 G disque, Python 3.12.3, quant-local-model PID 790 actif et timer Quant V2 actif. Acquisition lancée dans /home/ubuntu/jarvis-reuse.pj6wmLVd. Aucun résultat terminal ACQUISITION_EXIT, ni preuve de source/uv/poids téléchargés. Ne pas relancer acquisition à l'aveugle. Installation, modèle et profils actifs UNKNOWN/non démontrés. Coût facturation UNKNOWN.
