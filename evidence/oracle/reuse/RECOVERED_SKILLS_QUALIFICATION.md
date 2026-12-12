# Recette partielle F07/F10/F18 — 2026-12-12
PID 86702 : 9/9 tests synthétiques sur les véritables modules upstream récupérés, SHA256 contrôlés à l'import. Sans modèle ni requête réseau réelle. PID 86469 : dépendances Office/PDF absentes, 2.5 GiB disque Mac disponible ; pas d'installation. Les suites Office/PDF complètes restent à exécuter sur Oracle.
- RSS/Atom/JSON Feed, dates nominales et découverte relative : PASS synthétique. Date invalide provoque ValueError dans filter_entries : BLOCK veille automatique non validée ; valider ou isoler les entrées avant appel, pas de réécriture upstream.
- PDF : géométrie nominale, chevauchement et débordement : PASS ; coordonnées NaN et page 0 acceptées : BLOCK validation finale ; précontrôle valeurs finies et page positive requis. Pas de rendu ni création PDF qualifiés.
- Citations : déduplication, citation inconnue et quote absente : PASS ; quote fabriquée acceptée si le texte de preuve fourni par l'appelant la contient : BLOCK preuve autonome ; exiger lien indépendant URL -> récupération -> bytes/hash -> quote. Le ledger upstream ne prouve pas authenticité.
- arXiv : format de requête et rendu de fixture conformes, transport simulé ; aucun accès arXiv réel.
Pas d'activation. Ces résultats ne valent ni qualification Hermes ni recette Oracle.
## Réutilisation du runtime
Quant-Trade code/canonical deploy/oracle_local_backend_install.py blob 84f8ee1467b7c3ff275c8361a772571e8b8f0c89 : archive llama.cpp b11742, source 4c3c5810f87efe177949f1b85ae509d38a2a311f, SHA256 263700393b5a0f3547ca313ef6040c25482b569dc6aa387bf5a8ecb9949b159e. Code src/llama-arch.cpp tag b11742 blob 961011a2c760f7239fa66b53de0a1c4d1dee8b80 contient QWEN35. Documentation tools/server/README.md lue sur commit source exact : --jinja, --ctx-size, --parallel, /props, /slots. Réutiliser le binaire existant seulement après contrôle de l'archive/binaire et preuve de chargement, contexte, tool calls, RAM. Pas de second moteur téléchargé par défaut. Ne pas interrompre Quant hors procédure réversible.
Oracle : acquisition non confirmée ; accès agent bloqué précédemment, aucun contournement. M01R historique toujours UNKNOWN ; pas de rejeu.
- recovered-skills-tests.log SHA256 f799e26ee34d3025bca5581f4949a0d72b8f02c815806bf97b96bab887494830
- recovered-skills-challenge.json SHA256 ff18f47f989472ee5cea6e7e079d39e3ca901ce8866f247350ced89570c1cfa3
