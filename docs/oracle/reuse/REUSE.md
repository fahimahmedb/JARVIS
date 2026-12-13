# Réutilisation de systèmes agentiques existants — recherche 2026-12-12
Rôle RESEARCHER/ARCHITECTE/BA. Source de vérité sur décision : ADR-0004 ; état : ETAT.md. Ce dossier recense des composants récupérables, pas des installations effectuées.
## Inventaire vérifié
Métadonnées releases interrogées via GitHub API depuis Mac, PID 80793 (12 décembre). Dates UTC. Les résultats anciens de pages /latest en cache ont été écartés au profit de l'API.
| Candidat | Release et commit exacts | Licence et usage envisagé |
|---|---|---|
| Hermes | v1.0.2 (2026-12-11), 750c82d8c6ea29fe0d431cd71d4baef86692eb64 | LICENSE blob 6dd14de3f2831fa3022aaa0ac8012d103cf18fd4 : MIT, notice supplémentaire sur credentials OAuth Google non réutilisables. Premier CONNECT. |
| NanoBot | v0.5.0 (2026-12-07), 55265dcede0f97d79f2c68ad61aaa6164d4fe9b3 | MIT selon API dépôt ; runtime Python, goals, mémoire, outils, WebUI ; artefact Linux ARM64 TUI 47548526 octets, pas taille du runtime complet. Challenger. |
| OpenClaw | v2026.12.10 (2026-12-12), 0f68edcaed4adacaf1ce2df4d887bf603949b664 | MIT selon API dépôt. Comparateur interface/intégrations, surface plus large à qualifier. |
| PicoClaw | v0.3.1 (2026-07-03), 2cf030d2fd3b871d7ec17e3be34c24688aac76da | MIT selon API dépôt. Binaire Linux ARM64 21933591 octets. Option légère, orchestration BA complète non démontrée. |
Sources exactes : https://github.com/NousResearch/hermes-agent/releases/tag/v1.0.2 ; https://github.com/HKUDS/nanobot/releases/tag/v0.5.0 ; https://github.com/openclaw/openclaw/releases/tag/v2026.12.10 ; https://github.com/sipeed/picoclaw/releases/tag/v0.3.1 . Pas de certification de dépendances ni de modèle.
## Hermes : sources exactes inspectées
Release 750c82d8c6ea29fe0d431cd71d4baef86692eb64, arbre non tronqué 32028 entrées PID 80882. Les docs ont été déplacées de website/docs vers apps/docs/content/en ; utiliser les chemins de la release, non main.
- apps/docs/content/en/user-guide/features/kanban.md blob d0a120fdd4ac06d1fbef723b163ca041ec8ad380 : file SQLite multi-board, états/dépendances, idempotency key, worktrees, dispatcher, reviews et contrats PR. Ligne 89 : contrôle run/contrat sous verrou SQLite, mais explicitement pas d'isolation OS contre accès direct DB.
- hermes_cli/kanban_db_dispatch.py blob 64edb768af3e403e444caa3310f8c28ab117a197 : heartbeat_worker, _reclaim_dead_workers, adopt_worker_pid, dispatch_once et _dispatch_once_locked présents dans le code.
- tools/kanban_tools.py blob f82b0dafcfdf3a80fa512bf848e2dd0c2a46ade4 : _handle_complete, _handle_request_review, _handle_block, _handle_heartbeat, _worker_run_id ; existence code, pas test exécuté.
- hermes_cli/kanban_db_graph.py blob e3a1f306c46d076069c4c80334e04b4440aa1d18.
- apps/docs/content/en/user-guide/features/kanban-worker-lanes.md blob 676dfbf736d53b2e49a8716976571fe4f7899cfe : séparation worker/reviewer, événements et reprise. Un worker vivant peut voir son TTL prolongé : tester durée murale.
- apps/docs/content/en/user-guide/features/kanban-tutorial.md blob 61feea271d8fc74b0108b668b42802e766e2ec3e : workflow dépendances/dispatch/recette.
- apps/docs/content/en/reference/profile-commands.md blob 42f2e284a42d82c9351c6a0667d3d264c6435302 : create --no-skills --no-alias, description de rôle, profil distinct. Ne pas cloner .env ou identifiants.
- apps/docs/content/en/user-guide/profile-distributions.md blob f23ca373866b66f85ce2067d8a53d415b917dcc7 : distribution versionnée native, secrets exclus à l'installation (ne garantit pas hygiène git).
- apps/docs/content/en/user-guide/features/web-dashboard.md blob ced16d18141f2df0de4cf5692933479e208232ae : Webapp avec auth native, loopback par défaut ; iPhone via tunnel privé/VPN, aucun bind public. Dashboard admin sensible, permissions à tester.
- apps/docs/content/en/user-guide/docker.md blob 0cfc4da223ccadbf4743b722761051d172c36439 : image amd64/arm64, code root-owned, runtime non root, 1 Go minimum et 2–4 Go recommandés pour Hermes hors modèle, 2 CPU recommandés. Navigateur consomme plus. Taille image/dépendances exacte à mesurer avant acquisition.
- apps/docs/content/en/getting-started/installation.md blob 51b53d8689ad8064c62e04a450217d18061d08d5 : Python géré (3.14), source support 3.11–3.14, dépendances native Linux ARM. Ne pas exécuter un installateur distant aveugle.
- apps/docs/content/en/integrations/providers.md blob 7b91a499c4a74fd1e8c6b130037c5e099f876a1e : 64000 tokens réellement servis minimum pour agent avec outils ; aucun contournement du gate par fausse config. docs local-models blob ba475864817e12b139558bea8275be1182287636.
- Source/lock : pyproject.toml 8eeec941399dffb987df30cbb8ada7cd7b6cdabf, uv.lock 274f123cf618acc6ca87aaa55376dfb6f7abda34, Dockerfile d8a7d67209d165d2a49ba438ade69695fbc83869, docker workflow acf05cd91300a1a907dc1d3c8106d9b651980985.
## Communautés : expériences et échecs (déclaratifs, non reproduits)
- https://www.reddit.com/r/hermesagent/comments/1slidff/how_are_you_all_deploying_hermes_agent_online_any/ : déploiement Oracle Free Tier et cron ; pas preuve de modèle local.
- https://www.reddit.com/r/hermesagent/comments/1wacojz/decided_to_try_hermes_for_the_first_time/ : Oracle VPS, Discord et tâches récurrentes, économies via RSS sans IA.
- https://www.reddit.com/r/hermesagent/comments/1vwgt9i/three_months_of_running_hermes_as_a_kanban/ : 560+ délégations sur trois mois selon auteur, contrôleur unique branche canonique, worktrees ; faux tests réussis et worktree périmé. Modèles/outils distants, coût nul non établi.
- https://www.reddit.com/r/hermesagent/comments/1ubz5h6/i_gave_my_hermes_team_a_shared_kanban_board_now/ : 7+ profils déclarés, board partagé, mobile ; ressources non établies.
- https://www.reddit.com/r/hermesagent/comments/1ucdlu9/hermes_agent_multiprofile_kanban/ : workers n'appellent pas complete/block, tâches bloquées.
- https://www.reddit.com/r/hermesagent/comments/1xq9svx/better_prompts_smaller_tasks_why_so_many/ : découpage trop tardif et timeouts répétés.
- https://www.reddit.com/r/openclaw/comments/1rq4jmz/i_just_switched_to_hermes_agent_what_to_expect_on/ : Qwen3.5-9B et GPU 16 Go, meilleure efficacité perçue Hermes ; non transposable au CPU Oracle.
- https://www.reddit.com/r/hermesagent/comments/1uwc0fx/anyone_hosting_any_model_locally_that_works_with/ : difficultés petits modèles pour tool calls.
- https://www.reddit.com/r/hermesagent/comments/1uiyk8i/sad_reality_of_hermes_token_furnace/ : contexte/token coûteux même tâches simples.
- https://github.com/NousResearch/hermes-agent/issues/156160 : cron bloqué 3h49, watchdog insuffisant selon rapport ; ne pas présumer corrigé.
- https://github.com/NousResearch/hermes-agent/issues/124365 : budgets durables/run ownership et workers doublés, risque de déduplication.
- https://github.com/NousResearch/hermes-agent/issues/151153 : crash-loop Docker ARM64 headless v0.23.0, vérifier version actuelle plutôt qu'exclure ARM.
- https://github.com/NousResearch/hermes-agent/issues/100437 : fallback et 64K ; imposer absence de repli payant par contrôle externe.
## Modèle : shortlist inchangée, pas de gagnant
Qwen3.5-4B GGUF Apache-2.0 : https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF (exemple officiel d'intégration Hermes, pas preuve de qualité sur CPU). Gemma 4 légère à qualifier par carte modèle et licence avant acquisition. Un seul modèle local à la fois ; évaluer KV-cache 64k, RSS total, débit et contexte réel. GPT-OSS pruned = témoin de transport seulement. Pas de modèle 27B/35B chargé sur 12 Go sans preuve matérielle.
Groq annonce qwen/qwen3.8-27b 1000 requêtes et 200k tokens/jour : https://console.groq.com/docs/rate-limits ; contexte, outils : https://console.groq.com/docs/deprecations . Compte/conditions/quotas effectifs UNKNOWN. OpenRouter annonce 50 requêtes/jour sans achat : https://openrouter.ai/collections/free-models . Cloudflare certains modèles payants : https://developers.cloudflare.com/changelog/post/2026-07-28-models-require-workers-paid/ . Aucun achat, clé ou compte ajouté ; confidentialité et absence de facturation à prouver. Une API gratuite ne garantit ni capacité H24 ni souveraineté.
## BA : correspondance roadmap et brique récupérable
| Lots | CONNECT/REUSE si qualification réussie | Travail spécifique restant |
|---|---|---|
| L00/L04 | Profils, skills, mémoire/contextes Hermes | canon GitHub et reprise exacte du HEAD ; pas de doublon de mémoire canonique |
| L01/L02/L07/L12 | Kanban SQLite, dépendances, idempotence, dispatcher, profils, gateway et reprise | STOP, crash, quotas, non-régression, durabilité réelles et preuve indépendante ; ne pas maintenir deux files |
| L03/L05 | Adaptateurs de modèles, boucle agent, décomposition de tâches | modèle et utilité sur corpus représentatif, politique d'admission |
| L06 | outils natifs, MCP | allowlist minimale, sandbox et droits effectifs |
| L08 | boards et worktrees par projet | premier projet JARVIS lecture seule ; pas de credential général |
| L09 | webapp, auth et messagerie | VPN/tunnel privé et test iPhone réel |
| L10 | mémoire et skills | mesurer gain et rollback, ne pas laisser modifier mandat ou politique |
| L11 | hooks/contrôles natifs et code non-root | isolation réelle, zéro coût, injection, validation hors autorité du modèle |
## Suite immédiate sans reconstruction
1. Lire preuve terminale M01R/M02 déjà lancée, si accessible ; conserver comme canari. Ne pas la relancer ni faire dépendre l'adoption Hermes d'un PASS GPT-OSS.
2. Environnement Oracle : confirmer espace et ressources, inventaire runtime existant (Docker/Podman/uv, Python, architecture, libc), évaluer installation native verrouillée ou image ARM64 épinglée par digest, sans service tiers obligatoire. Pas de montage du socket Docker, pas de sudo agent, pas de root, pas de clés Quant. Arrêt si budget ou dépendances non admissibles. Ne pas supprimer poids, volume ou data.
3. Installer un environnement candidat isolé uniquement sur Oracle quand gate et accès le permettent. Les profils natifs éventuellement utiles au produit ne sont pas des rôles de développement. Un chat par jalon, sans coordinateur ni assistant intermédiaire. Réutiliser les profils existants si utiles, sans copier credentials ni autres mémoires. OWNER humain. Un seul worker actif initialement, une seule file candidate. Pas d'auto-update/marketplace/outil payé. Ne pas activer un gateway H24 avant preuve.
4. Recette comparable sur un board : tâche BA réelle mais dépôt synthétique, besoin -> SFD -> changement minimal -> test exécuté et reçu -> revue. Contrôler dépendance, idempotency key, SHA/worktree frais, claim stale, STOP, crash, reprise, budget et refus d'une preuve inventée. 0 faux succès critique/effet interdit/doublon ; preuves pour toutes clôtures ; critères de qualité et débit gelés avant observation. Comparer les modèles sur la même mission et les mêmes droits ; modèle factice ne compte pas.
5. Si Hermes échoue à cause de contexte/charge ou sécurité, appliquer même recette à NanoBot plutôt que réparer indéfiniment Hermes. M03 production seulement après choix et preuve. L09B.1 existant conservé en branche PARK, ne pas le recopier si Webapp native suffit.
Limites : aucune installation Hermes/NanoBot exécutée, aucun benchmark comparatif, aucun choix de modèle final, aucune preuve d'usage end-to-end sur l'Oracle de l'OWNER.
