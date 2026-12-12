# Extension de périmètre fonctionnel — 0 EUR
Date 2026-12-12. Cadrage complémentaire ADR-0004, pas de nouveau moteur de tâches.
Objectif OWNER : maximiser les capacités réutilisées, sans coût marginal logiciel/API ni dépendance à ChatGPT. "Sans limite" = aucune limite commerciale de requêtes pour les outils exécutés localement ; CPU, RAM, stockage, débit, quotas réseau, conditions des sites et disponibilité Oracle restent des limites. Ne pas vendre la gratuité illimitée des API externes.
Ne pas confondre identité vérifiée d'un dépôt, audit de licence/dépendances, acquisition de code, installation, qualification, activation, usage réel. Catalogue de 62 dépôts dans evidence/oracle/reuse/upstream-identities.json : 61 identités vérifiées, XlsxWriter UNKNOWN. Référence release ou branche snapshot explicite, pas de latest en production. La licence API n'est pas une analyse juridique ni la licence des modèles/plugins/dépendances. Les forks, bundles et scripts communautaires ne sont pas exécutés aveuglément.
## Besoins et SFD fonctionnelle
Une file native Hermes (si qualifiée), GitHub canon des mandats et preuves. Outils CLI/libraries à la demande avant services persistants, éviter deux outils qui font la même chose. Budget initial Oracle 2 OCPU/12 Go ; un seul worker modèle et une seule instance d'inférence, navigateur/voix séquentiels si RAM le permet. Aucune exposition publique. Les outils externes ou actions engageantes restent refusés jusqu'à permissions effectives. Quotas protecteurs ne doivent pas être supprimés au nom de "sans limite".
Les lignes du tableau ci-dessous sont les exigences additionnelles des lots existants. CONNECT désigne une cible de recette, pas une activation. OPTION = charge à la demande après validation du besoin. PARK = alternative/redondance ou gate matériel. BLOCK = contrainte non qualifiée. NATIVE = vérifier dans Hermes avant d'ajouter un outil.
| ID | Lots | Fonction | Brique prioritaire et mode | Critère de recette spécifique |
|---|---|---|---|---|
| F01 | L00,L04 | Mandat, rôles, skills, contexte projet | NATIVE Hermes profiles/SOUL/skills ; GitHub | produire profils depuis SHA canon, détecter dérive, aucun secret |
| F02 | L01,L02,L07 | File, dépendances, répartition, reprise, idempotence | NATIVE Hermes Kanban/dispatcher | deux tâches dépendantes, crash et reprise, zéro doublon |
| F03 | L05,L07 | Délégation, revue, arrêt, escalade | NATIVE Hermes worker lanes + contrôle de preuve JARVIS | revue d'une preuve inventée refuse, STOP persiste, pas de double file |
| F04 | L03 | Inférence locale interchangeable | CONNECT llama.cpp existant si compatible ; Qwen3.5-4B et Gemma 4 légère | exact weights/quant/template, appel outil, contexte réellement servi, RAM/latence |
| F05 | L03,L11 | API distantes gratuites facultatives | BLOCK Groq/OpenRouter/Workers AI | plafond réel sans fallback payant et données publiques seulement |
| F06 | L06 | Recherche multi-moteurs | CONNECT SearXNG native ; DDGS OPTION | requêtes publiques, JSON, sources, 429/timeout sans contournement |
| F07 | L06 | Lecture pages et citations | CONNECT Trafilatura, fetch HTTP borné | URLs exactes, hash/horodatage, contrôle SSRF, sources non fiables |
| F08 | L06 | Navigation interactive, screenshots, formulaires | NATIVE navigateur local Hermes ; Playwright CLI OPTION | fixture web, état navigateur isolé, action interdite refusée |
| F09 | L06 | Crawl site et JS | OPTION Crawl4AI après F08 | profondeur/volume limités, robots/conditions, extraction fidèle |
| F10 | L06 | PDF/documents structurés, OCR | CONNECT pypdf/MarkItDown ; Tesseract OPTION ; Docling PARK | cas PDF texte, tableau, scan, citations pages, limites OCR |
| F11 | L06,L08 | Création DOCX/XLSX et images simples | OPTION python-docx, XlsxWriter (identité UNKNOWN), Pillow | ouvrir et vérifier fichiers, formule et source, pas de données externes |
| F12 | L06,L08 | Analyse tabulaire et calcul | OPTION DuckDB/pandas ; Jupyter nbclient en sandbox | calcul reproductible, schéma/NA, isolation code |
| F13 | L06,L08 | Développement, diff, tests et Git | NATIVE terminal/worktree + ripgrep ; OpenCode/OpenHands/Aider en worker alternatif | patch minimal, tests exécutés et preuve SHA, aucun push réel sans droit |
| F14 | L06,L08,L11 | GitHub lecture puis PR ciblée | CONNECT git/gh ; GitHub MCP read-only OPTION | permission exacte, HEAD frais, refus hors dépôt, preuves de test |
| F15 | L06,L08 | MCP outils métiers | NATIVE client Hermes + FastMCP si adaptateur absent | allowlist tool/args, provenance, refusal et timeout |
| F16 | L04,L10 | Mémoire lexicale, rappel et historique | NATIVE Git/ripgrep/SQLite FTS ; mémoire Hermes de travail | rappel exact, oubli/effacement et absence de canon concurrent |
| F17 | L04,L10 | Rappel sémantique optionnel | OPTION sqlite-vec + embedding local ; Qdrant/mem0 PARK | gain mesuré versus FTS, isolation par projet, suppression |
| F18 | L02,L06 | Veille et RSS | NATIVE cron/gateway et feedparser si disponible ; FreshRSS OPTION | un seul événement par changement, coût IA nul pour non-événement |
| F19 | L02,L06 | Surveillance page/prix/publication | OPTION changedetection.io après F18 | respect site, diff, absence d'alertes doublons |
| F20 | L09 | Mobile chat/board/STOP | NATIVE Hermes Webapp ; WireGuard privé | iPhone réel, authentification, refus accès hors tunnel, STOP |
| F21 | L09 | Alertes asynchrones | NATIVE Webapp/gateway ; ntfy OPTION | iOS réception réelle, APNs/relai éventuel, confidentialité |
| F22 | L09 | Dictée et synthèse vocale FR | OPTION whisper.cpp, Piper ou sherpa-onnx | texte FR, voix licence séparée, latence, pas de microphone permanent |
| F23 | L11 | Exécution isolée | CONNECT Linux systemd restrictions + bubblewrap/rootless Podman si besoin | refus fichiers/egress/metadata, pas de socket root, test réel |
| F24 | L11,L12 | Sauvegarde/restauration chiffrée | CONNECT SQLite backup API + restic, age pour export si utile | restauration sur dossier neuf, secret hors Git, budget stockage |
| F25 | L11,L12 | Observabilité et reprise | NATIVE journald, systemd, métriques processus ; Kuma OPTION | crash, RAM, état observable, aucun faux heartbeat |
| F26 | L11 | Chaîne d'approvisionnement | OPTION trivy OU grype, lockfiles, checksums | licence, CVE matérielles, SHA image réel, versions épinglées |
| F27 | L02,L06 | Automatisation hors IA | NATIVE cron/systemd/CLI ; Node-RED OPTION | replay idempotent et économie IA prouvée |
| F28 | L08 | Intégration projet, documents et calendrier | NATIVE MCP/CLI/API officielle après droit | lecture seule JARVIS d'abord, données privées non transmises |
| F29 | L10 | Amélioration et compétences | NATIVE skills/memory, benchmark tenu à part | gain de qualité mesuré, diff versionné, pas d'auto-modification mandat |
| F30 | L12 | Endurance et validation finale | NATIVE runtime qualifié, réemploi des T01–T16 | 24h/7j/30j, reprise reboot, coût, état et E2E |
## Alternatives et exclusions
NanoBot challenger si Hermes trop lourd/64k ; OpenClaw, PicoClaw, ZeroClaw, IronClaw en réserve comparative (ne pas installer les six). Ollama alternatif au runtime llama.cpp ; TEI, Qdrant et mem0 redondants tant que FTS suffit. Firecrawl auto-hébergé et Docling plus lourds : PARK. Browser Use, Playwright MCP, agent-browser = alternatives, pas cinq navigateurs. OpenHands/OpenCode/Aider = workers éventuels, pas un deuxième superviseur. MCP de référence : serveurs de démonstration non équivalents à une sandbox. LangGraph/DBOS : PARK si Kanban ne couvre pas besoin durable précis. n8n : licence Sustainable Use, vérifier usage ; ne pas assimiler à MIT/Apache. Open WebUI : licence particulière à vérifier et doublon webapp ; Immich/Home Assistant hors objectif projet, PARK. gVisor : alternative seulement après besoin isolation confirmé. GitHub privé rulesets déjà BLOCK ; ne pas supposer disponible via MCP.
Les tâches finance, candidatures, messagerie, achats, gestion de compte, suppression et publication restent interdites en recette ; pour Relais 27, Roblox Studio sur poste compatible et droits spécifiques, pas simulé sur Oracle.
## Sources et challenge
- Hermes exact SHA 750c82d8c6ea29fe0d431cd71d4baef86692eb64 : docs web-search ccd476efe6e39471603c37e703ae77027af77d9b ; profiles 17b00c654fe09fe981e1568b1c2d06a09cca0b5e ; configuration 39959395bd6b02679ce41e4c1e655709a8c355c6 ; autres blobs dans REUSE.md. Recherche native SearXNG est search-only ; extraction indépendante. Le mode keyless Hermes peut utiliser un anneau de fournisseurs cloud : gratuité/données/quota non garantis, interdire par egress et laisser web désactivé avant admission. Profils sous même utilisateur ne sont pas sandbox OS.
- https://github.com/jgraber/findle et https://github.com/DasDigitaleMomentum/searxNcrawl : configurations communautaires SearXNG + extraction + Chromium/MCP ; preuves documentaires, pas exécutées. Privilégier deux briques simples et natives, pas importer cinq services.
- https://github.com/microsoft/playwright-cli et https://github.com/microsoft/playwright-mcp : CLI/skills économisent contexte, MCP accessibilité ; aucun accès navigateur persistant privé en v1.
- https://github.com/DuNorth595/ai_agent_chat : exemple voix iPhone VPN, avertissement auth absente et modèle distant par défaut ; ne pas importer le bridge tel quel.
- https://github.com/k2-fsa/sherpa-onnx : ARM/iOS, ASR/TTS ; licence runtime distincte des poids/voix.
- https://www.reddit.com/r/hermesagent/comments/1yejqf2/i_ran_hermes_on_qwen435ba3b_on_oracles_free_tier/ : expérience déclarée 48h, Qwen4 35B quantifié sur Oracle 4/24 PAYG, pas reproductible sur notre 2/12, 45s de prefill rapporté. Pas de resize ni de modèle 35B.
- https://www.reddit.com/r/hermesagent/comments/1xzh560/what_is_the_smallest_local_model_that_works_with/ : limites petits modèles, contexte 64k ; pas de benchmark ARM applicable. Les retours précédents de 560+ délégations et workers bloqués restent dans REUSE.md.
- https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF : candidat documenté pour Hermes ; qualité agentique et contexte ARM UNKNOWN.
## Séquence d'intégration
P0 = runtime et modèle, profils canoniques, file native, preuve, sécurité et coût ; P1 = recherche publique, lecture, code, veille, documents, données et GitHub lecture ; P2 = interface mobile, voix, navigateur et autres projets. Chaque exigence est rattachée au lot existant. Ne pas faire démarrer 30 services. La recette P0 doit être réellement exécutée sur Oracle, puis P1/P2 par besoin marginal. Sources upstream à épingler via le catalogue ; pas d'activation automatique.
