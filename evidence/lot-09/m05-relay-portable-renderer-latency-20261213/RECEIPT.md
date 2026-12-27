# M05 — relais : construction déportée et hydratation des longues sessions

2026-12-13 — DEV composant hors Oracle/Mac. OWNER a désigné ce fil pour la reprise des nouveaux lots indépendants ; activité de l'ancien fil UNKNOWN. Aucun rejeu pilote HTTPS, aucun build, aucune activation, aucune recette iPhone, aucun accès privé à l'infrastructure, aucune mutation des fichiers existants. Budget additionnel engagé 0 EUR ; facture globale UNKNOWN.

## Identités et périmètre
- Reprise main 24c71dcd3c191f68785f18652f8184215050cb41 ; MANDAT 35bc114d3f9a5f01dda3ac214353ab773109289d, AGENTS 00c4fa2fdc99781629b9a4ad7b0244f639c7aa35, ROADMAP 5acf037462fd33c29af5c11c6bb14769a6a65a80, ETAT 8d26e98fd9c6b80328240de7f59c47c928372050.
- Reçu transport inchangé : evidence/lot-09/m05-tailscale-enrollment-20261213/RECEIPT.md, blob 7bed704c17b2719c438a2e986adcc8a3e0428eea ; derniers PID 835547/835567, renderer absent à observation historique. HTTPS statique fermé, pas C01 complet. Ne pas rejouer.
- Hermes exact NousResearch/hermes-agent@750c82d8c6ea29fe0d431cd71d4baef86692eb64. Sources reçues via GitHub par ref épinglé, identités de blobs retournées par API, pas de rehash indépendant des blobs. Garde existante tools/m05_renderer_preflight.mjs 8982697f6d9467e5d2e062cb3d78125f9d8dd500.
- Publication isolée : relecture main ada9e70eb0c5667ad02f05d4b445f94efd9d6c1b (2 commits M03, aucun changement M05, reçu identique), arbre non tronqué, 37 branches, nouvelle branche et chemin absents, aucun workflow dans .github/workflows, dépôt privé, permissions pull/push retournées true. Nouvelle branche dev/m05-relay-portable-renderer-latency-20261213 ; aucune écriture main/ETAT, pas de PR ni merge. Cela isole les écritures, ne démontre pas l'arrêt de l'ancien fil.

## A — portabilité du renderer : test réellement exécuté
Source scripts/build/freshness.mjs blob 70713114fcde7dd5229911cc1d5f9f88c60ad0d7. Extraction textuelle depuis export function outputIntact jusqu'à /** True when, suppression de export uniquement. Fonctions natives outputIntact, hostReceipt, productCurrent évaluées dans l'interpréteur JS du chat ; adaptateurs explicites readFileSync (JSON mémoire), join, outputHash (valeur fixture), preparedPaths, stampClock, buildInputs, process (plateforme/arch/version simulées), receiptName, staleMarker. Pas de filesystem réel, de calcul SHA256 natif, de compilation ou de Node 26 réel. Premier RED : same-host freshness false parce que le harnais omettait receiptName/staleMarker ; correction harnais seulement, contrôle hostReceipt et same-host true, puis campagne complète.

Résultats GREEN (attendu = observé) :
1. same-host freshness true
2. cross-arch freshness false (linux/x64 vers linux/arm64)
3. cross-OS freshness false (linux/x64 vers darwin/arm64)
4. cross-arch integrity true
5. cross-OS integrity true
6. tampered output integrity false
7. different source same host freshness false
8. different source output integrity only true
9. different VITE environment freshness false
10. different Node version freshness false
11. different Node version integrity true

PASS_SCOPE_M05_NATIVE_RECEIPT_HOST_MATRIX_ADAPTED_FIXTURE (11/11). Ce verdict porte sur les branches natives de décision, non sur la portabilité effective des fichiers compilés. Contre-exemple : outputIntact vrai ne prouve ni provenance ni source courante ni environnement de build. Ne jamais falsifier platform/arch/node dans le reçu.

Décision REUSE/CONNECT candidate :
- scripts/build/webapp.mjs f80715a8030419120abed1239a93614bef82b7ea : compile Vite, manifeste natif, conservation des chunks précédents si intacts, reçu natif ; apps/desktop/scripts/build-webapp.mjs d5bb0ca97a19a678a795a47c2b48d79486958fa3 : workspace privé, scripts d'installation désactivés, Electron non téléchargé, --deps-only / --no-install.
- hermes_cli/webapp.py 283630c34aa163409e2430bf7c1dc878690e6dd3 : HERMES_WEBAPP_DIST est la voie native d'un bundle préconstruit ; ne vérifie que présence index dans cette branche. gateway/webapp_listener.py 9263a6d1753c366f5fb8705693e5037dea95f8ac : vérification index/stale pour bundle_missing_reason. Ces contrôles ne sont pas une admission ; ne pas utiliser --skip-build ou DIST_ENV comme contournement.
- Tester un vrai bundle sur hôte admis hors ARM si capacité prouvée, au pin exact, PM lock aebdcea15058750a7eb82f92b0c16e479fe474ac, Node26.12.1/pnpm12.15.0, environnement VITE_*/NODE_ENV sans secret et sourceHash comparé à la cible. Conserver receipt natif sans réécriture, empreinte du reçu obtenue du constructeur de confiance hors bundle, vérification native outputIntact et garde M05 sur cible scellée, contrôle régularité des fichiers, aucune modification possible entre vérification/usage. Mesurer temps acquisition/build/transfert, octets, CPU, RSS/pic cgroup, erreurs et intervention humaine. Taille et capacité AMD 1 Go UNKNOWN, Mac 8 Go facultatif ; aucun nouveau droit ni déploiement. Si l'ancien fil construit déjà, réutiliser son résultat au lieu de recommencer. No ARM build concurrent avec inférence. Transport de l'artefact et gateway admis distinctement.

## B — réactivité des longues sessions : test réellement exécuté
Source apps/desktop/src/api/sessions.ts blob fe62dd2fbbe72dd89db27027295e6a1d232fa716. Exécution JS des corps natifs de getLatestSessionMessages, clearLatestSessionMessagesPrefetch, completeTranscriptForOrderlessBackend, getAllSessionMessages et fonctions/cache auxiliaires. Effacement textuel des annotations TS et interface ; pas de changement des corps de décision. Adaptateurs de route, API et tail recorder ; pageHonorsLatestOrder simulé par echo pagination.order. 5000 lignes synthétiques {id,role:'tool',content:'x'.repeat(4096)}. API simulée : latest = dernières limit lignes ; oldest ou legacy = tranche offset/limit ; troncature de contenu si toolPreviewChars. Aucun réseau ni navigateur.

Résultats GREEN (attendu = observé) :
1. 3 lectures concurrentes seed/consume/consume -> 1 appel
2. référence du résultat identique pour les 3
3. 120 lignes initiales
4. dernière ligne id5000
5. aperçu 2048 caractères
6. lecture séquentielle après consommation -> 2 appels cumulés
7. passive/foreground -> 2 appels séparés
8. identifiant commun, connexions a/b -> 2 appels séparés
9. backend sans echo order -> 5000 lignes complètes
10. fallback legacy -> 12 appels incluant page initiale et page vide terminale
11. passive conservé sur tous les appels legacy
12. pagination absente du résultat legacy complet
13. maxJsonChars=1000 -> refus safe-load

Mesures exactes de JSON.stringify(messages).length : 250441 caractères page initiale, 20673894 caractères intégral, réduction 98.78861234366395% ; ASCII fixture, sans enveloppe HTTP, compression, temps de réseau ni rendu. 143 ms observés pour cette campagne JS complète ; pas un benchmark comparatif, ni latence iPhone, ni mesure CPU Oracle. 13/13 assertions exécutées/réussies ; PASS_SCOPE_M05_NATIVE_TRANSCRIPT_HYDRATION_ADAPTED_FIXTURE. Aucun cumul avec bancs précédents.

Décision REUSE : conserver le natif 120 lignes / aperçu 2048 et coalescing exact (owner+profil+session+passive), sans cache supplémentaire ni réglage opportuniste. Vérifier renderer/gateway mêmes versions : contre-exemple legacy entraîne chargement intégral, et doit rester visible comme coût/limite. Les résultats d'outils structurés peuvent rester entiers ; la fixture ne les couvre pas. Aucun changement de code produit ; pas de preuve UI responsive ou de non-auto-start réelle. Mesurer au futur essai admis M05-C03/C09/C10/C14–C23 : taille réellement reçue, navigation/saisie pendant mission longue, temps première vue, latence action/accusé/effet STOP séparés, déconnexion/reconnexion sans duplication, durée mission, qualité, erreurs, autonomie, CPU/RAM, interventions OWNER. Garder les seuils et INT existants ; ne pas déclarer la performance du produit à partir de ces fixtures.

## Prochain geste et limites
BLOCK_M05_NATIVE_BUILD_TOOLCHAIN_MISSING reste dernier état publié du stock Oracle ; BLOCK_RELAY_EXCLUSIVITY_UNPROVEN sur build/gateway/recette déjà possibles dans l'ancien fil. Vérifier un nouveau reçu ou une preuve de fin/prise de lot avant toute opération distante. Nouveau lot indépendant préparé, aucun service, aucun jeton, aucun changement de pare-feu, aucun accès Quant. F21/F22 PARK. Aucune qualification produit ni revue indépendante inventée ; intégrer ce seul reçu après réconciliation, ne pas refaire les tests sans contradiction matérielle.