# M05 — reprise réelle, réemploi upstream et régression pagination

2026-12-13 — lot indépendant du build/gateway en cours éventuel dans le fil initial. Reprise main ada9e70eb0c5667ad02f05d4b445f94efd9d6c1b, ETAT 8a86af048d39bd94414b5ce3d1dfda5c2af7b58b, reçu transport 7bed704c17b2719c438a2e986adcc8a3e0428eea ; branche relais 336353432c0c56d158e30a7abaa3234b69b82dad, reçu précédent 49c01cb1ff9131fd945575f3c7d7ca22fb83264e. Les deux campagnes précédentes ne sont pas rejouées. Aucun changement de pin global, de droit, de service, de règle réseau, de stock, de projet réel ; aucun téléchargement massif, aucune dépense engagée.

## A — observation actuelle, lecture seule et absence de doublon
- Connecteur Desktop Commander : Mac a49046cc-94c2-4f5c-81a1-95d0fef7d4f3 et Oracle 8ceea4d9-4c05-4e47-8030-07f293642676 Online ; list_sessions chacun = No active sessions. Cette surface ne couvre pas tous les processus détachés et ne prouve pas l'état de génération de l'autre fil.
- Oracle PID 836420 terminé, sortie brute (UTC retournée par l'hôte) :
```
M05_READONLY_PREFLIGHT
2026-12-13T17:36:33Z
KNOWN_PRIOR_PIDS
END_M05_READONLY_PREFLIGHT
```
Commande ciblée : ps -eo pid=,uid=,comm= | awk '$2==994 && $3 ~ /^(node|pnpm|vite|hermes|python|python3|uv|esbuild|rolldown)/ {print}' ; ps -p 835547,835567 -o pid=,uid=,comm= . Aucun PID correspondant ; pas d'arguments/secrets/inspection des autres projets.
- Oracle PID 836431 terminé, lecture sous identité déjà admise via sudo -n -u jarvis-qual, Python stdlib avec -I : os.path.lexists des six chemins dans /var/lib/jarvis-qual/hermes-source, git rev-parse HEAD ; sortie :
```
M05_STOCK_READONLY 994 987
ROOT True
.git PRESENT
apps/desktop/dist-webapp/index.html ABSENT
apps/desktop/dist-webapp/hermes-build.json ABSENT
.build/webapp-workspace ABSENT
.build/webapp-workspace/node_modules ABSENT
.web_ui_build.lock ABSENT
SOURCE_HEAD 0 750c82d8c6ea29fe0d431cd71d4baef86692eb64
END_M05_STOCK_READONLY
```
PASS_SCOPE_M05_CURRENT_STOCK_READONLY_OBSERVATION. Aucun build détecté dans le périmètre inspecté, renderer toujours absent. Absence de verrou/fichiers/PID ne prouve pas que le lot n'est plus réservé par l'autre génération. Code de sortie du processus global non fourni par connecteur ; git rev-parse code0 explicite. Aucun autre essai distant, ni ping/rejeu HTTPS, ni modification ou lancement d'un service.

## B — REUSE précompilé : preuve primaire et coût
Hermes v1.0.2 release GitHub ID 477700309, publié 2026-12-11T08:05:57Z, assets GitHub 0. Tag annoté refs/tags/v1.0.2 objet 1b2bfa83bc7b66bfeafaacacaf711e560df19ee6, pointe exactement vers le pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64, vérification GitHub unsigned (pas de signature démontrée). Message JSON : claimTag rc.3-v1.0.2, claimTagObject a1a2731bfdee01415e48244410b87759ad097a74, candidateManifestSha256 72560c7789d565c2298117777273794e555396aa728196bc392b5c7b72c05c04, dockerManifestDigest sha256:08cb9e4a747055943ab6e7d9c3940c1a622cd032e7bf2f0c63cf9afcb080158a. L'objet claim tag pointe aussi vers le pin ; release rc.3 GitHub GET 404, non assimilée à absence CDN.
- Dockerfile exact blob d8a7d67209d165d2a49ba438ade69695fbc83869, lignes 350–365 et 392 : étape webapp_build distincte, recette native --deps-only puis build, COPY --from=webapp_build /opt/hermes/apps/desktop/dist-webapp /opt/hermes/apps/desktop/dist-webapp. Image officielle candidate contient donc ce chemin par construction déclarée, octets non inspectés. Workflow Docker acf05cd91300a1a907dc1d3c8106d9b651980985 : build par arch/variante, publication par digest.
- API Actions head_sha exact : 60 runs listés. Stable Publication 48690384698 success, Docker Build/Test/Publish 48690092866 success, Nix 48690092864 success ; zéro artifact déclaré sur ces trois runs. Run rc.2 48690596348 cancelled, inventaire paginé 230/230 IDs uniques ; aucune archive renderer autonome nommée. Exemples archives images complètes : slim-arm64 16475938966 3155358374 octets, slim-amd64 16475808785 3371770534 octets, desktop-arm64 16476863183 3746190505 octets, desktop-amd64 16476038147 3957831337 octets. Ces archives rc.2 ne sont pas le reçu rc.3 stable ; aucune acquisition. 
- Accès métadonnées Docker Hub tag v1.0.2 par navigateur web : URL non accessible, manifest/layer bytes/digest individuels UNKNOWN. Pas de nouveau jeton ni pull. Ne pas installer Docker, démarrer une image ou télécharger 3–4 Go pour la seule UI.
Décision : REUSE candidat du renderer seul extrait d'une couche immuable, seulement si chaîne de provenance de release + manifest + couche + taille bornée démontrées et voie d'acquisition admise, puis vérifier artifact/seal avec garde existante et octets exacts. Aucun PASS d'artefact. Sinon conserver build natif déporté dès exclusivité/capacité démontrées. Pas de changement d'architecture.

## C — nouvelle contradiction matérielle : pagination avant connexion
Release v1.0.2 (https://github.com/NousResearch/hermes-agent/releases/tag/v1.0.2) déclare une dérogation Desktop core E2E Linux shard4 relative à Webapp paging, fix attendu au patch suivant. PR native https://github.com/NousResearch/hermes-agent/pull/167835, merged 2026-12-11T02:05:14Z, merge SHA 1728ea376c37338d7204fcf30c7ad1d9d46bc006, head 3e2210a21ecec38b3a1918f7e7e1c1985acbb6df ; deux chemins index.tsx et runtime-backfill.test.tsx. Le reçu upstream décrit le défaut (clic avant liaison runtime, garde de commit figée, plus de pagination) et son RED/GREEN ; ces exécutions upstream ne sont pas celles de JARVIS.

Nouveau banc JARVIS réellement exécuté en interpréteur JS :
- apps/desktop/src/app/chat/index.tsx au pin blob fe0b30ebf55962c05ca29f1a8b80f9725fde60cc, au merge du correctif blob 4a0f70ceabe693a3181643c594d12cc9d3ff994d ; apps/desktop/src/components/assistant-ui/thread/list.tsx au pin blob a76f1ebabb512d9779c5b406354bb576b04a7e74. Sources retournées par API GitHub aux SHA exacts, pas de rehash indépendant.
- Extraction native expandWindow de 'const expandWindow = useCallback(' jusqu'au commentaire '// An open history page' ; seule annotation 'beforePrepend?: () => void' effacée. Extraction native growWindow depuis 'const growWindow = useCallback(async () =>' jusqu'à '// Prepend an older page'. Corps inchangés ; useCallback identité ; compilation Function avec injections explicites de refs, store, merge, HTTP simulé et historique. Même growWindow du pin pour les deux variantes afin d'isoler le correctif. Fixture : runtime initial null, storedId=stored, tail unique, historique fermé, backfill disponible, windowed=false, signature stable ; clic puis bind runtime puis clic. Le backfill simulé applique ['older'] seulement si isCurrent(). Contre-épreuves windowed, no backfill, overlap, stale et history.
- 14/14 assertions de discrimination exécutées, attendus == observés :
```
PIN early: guard="tail-signature", fetches=0
PIN after bind + next click: fetches=0, rows=["tail"]
FIX early: guard=null, anchors=0
FIX after bind + next click: fetches=1, rows=["older","tail"], anchors=1
FIX materialized: pages=2, fetches=0
FIX no backfill: fetches=0, guard=null
FIX overlap: guard=null, anchors=0, fetches=1
FIX stale: rows=["tail"], guard=null
FIX history: historyCalls=1, fetches=0
```
RED_SCOPE_M05_PIN_EARLY_PAGING_ADAPTED_FIXTURE ; GREEN_SCOPE_M05_UPSTREAM_PAGING_FIX_ADAPTED_FIXTURE. 4 assertions constatent le défaut du pin, 10 attestent les branches attendues du correctif ; ne pas présenter 14 PASS produit. Aucun rendu React, aucun navigateur, aucune exécution réseau ni modèle. Les 13 assertions d'hydratation du reçu précédent restent valides dans leur scope API mais ne prouvent pas la réactivité E2E.

Décision : retenir le correctif upstream minimal #167835 comme candidat distinct, ne pas promouvoir ni changer pin Hermes commun. Avant recette des longues sessions, couvrir explicitement clic précoce avant session.resume, nouvelle tentative après liaison, conservation du scroll et absence de double effet. Si le défaut est réel sur renderer exact, appliquer uniquement delta admis puis requalifier le renderer/gateway exact et les protections ; pas de mise à jour générale Hermes ni régression M02–M04. Ne pas attendre toutes les optimisations pour une consultation synthétique de base admise.

## Suite
BLOCK_RELAY_EXCLUSIVITY_UNPROVEN subsiste sur build/gateway : ancien fil peut encore réserver/commencer sans trace actuelle. Réutiliser le premier artefact valide reçu plutôt que lancer un doublon. Prochain geste effectif : preuve de clôture/prise exclusive du lot de construction ou source d'artefact exact admise de taille bornée, puis garde native/indépendante et gateway local. Le Mac reste renfort facultatif ; aucun essai Mac par ce lot. Les deux bancs précédents et ce lot sont publiés isolément sur la branche relais ; pas de mutation main/ETAT, pas de fusion. Vérification pré-écriture : HEAD main inchangé, HEAD relais 336353432c0c56d158e30a7abaa3234b69b82dad, arbres non tronqués et chemin nouveau absent. Aucune revue indépendante ni recette produit revendiquée.

## D — réception exacte du delta natif, sans changement du pin

API GET /repos/NousResearch/hermes-agent/pulls/167835/files?per_page=100 : exactement deux fichiers, patch unifié disponible pour chacun. Les deux blobs du pin et les deux blobs du merge ont été lus par SHA. Application stricte en mémoire du patch API : positions et comptes old/new de chaque hunk vérifiés, chaque ligne de contexte et de suppression identique, aucune recherche approximative/fuzz, concaténation des lignes préservées. Comparaison exacte des chaînes de contenu produites avec les fichiers retournés par l'API au merge SHA 1728ea376c37338d7204fcf30c7ad1d9d46bc006.

| Fichier | Blob base exact | Blob résultat correspondant au merge | Résultat |
|---|---|---|---|
| apps/desktop/src/app/chat/index.tsx | fe0b30ebf55962c05ca29f1a8b80f9725fde60cc | 4a0f70ceabe693a3181643c594d12cc9d3ff994d | 1 hunk, +43/-38, contenu identique |
| apps/desktop/src/app/chat/runtime-backfill.test.tsx | 1a04b502c9270ecaaeb9c5c569fe60ac0796ec49 | 214b2525012be5547284536d551f05f3594c5280 | 1 hunk, +68/-0, contenu identique |

PASS_SCOPE_M05_UPSTREAM_PAGING_DELTA_EXACT_TEXT_APPLICABILITY (2/2). Pas de git apply local, pas de rehash indépendant des blobs, pas de build, pas de promotion. Le delta minimal produit les deux contenus upstream exacts sur la base épinglée : pas besoin d'importer les autres commits de la branche upstream. Prochaine action, après preuve d'exclusivité : intégrer ce seul delta dans une copie de construction M05 admise si retenu, conserver le pin et le SHA du delta séparément, vérifier les blobs produits avec git hash-object avant compilation, exécuter le test natif et la recette Webapp. Le renderer résultant ne doit pas être présenté comme un artefact non modifié de v1.0.2 ; identité de génération, sourceHash et reçu doivent refléter les deux fichiers réels. Aucun changement de code JARVIS ou Hermes effectué par ce témoin.


## E — livraison matérielle du patch et disponibilité réelle des constructeurs

Reprise main ada9e70eb0c5667ad02f05d4b445f94efd9d6c1b, reçu transport 7bed704c17b2719c438a2e986adcc8a3e0428eea, branche relais b39af22b8cf15ad7ea1d3f4c80a0245f2af04d03. 40 branches relevées, aucune autre branche M05 nouvelle. Les campagnes antérieures ne sont pas rejouées.

- Artefact applicable : [hermes-167835-pinned.patch](./hermes-167835-pinned.patch), commit 29bcbe2f1df0995dc20d6a17fea412c850683f06, blob Git ebc8501d88434a1666fb2207b6ec8559d328da38, 7404 octets UTF-8. Diff du commit vérifié : seul ce nouveau fichier, 175 lignes. Modes 100644 confirmés pour les deux chemins sur les arbres exacts du pin et du merge (arbres non tronqués).
- Nouveau contrôle d'identité : calcul indépendant en mémoire du SHA-1 Git (en-tête blob + taille UTF-8 + NUL + octets) pour les 4 fichiers complets, concordance 4/4 avec les blobs API. Autocontrôle du hash sur SHA1("abc") et blob vide : 2/2. Application stricte des 2 hunks et rehash des deux résultats : 2/2 exacts. Deux mutations ciblées de ligne de contexte au début des hunks : rejet 2/2. Premier essai du témoin adversarial a modifié une occurrence homonyme hors hunk et n'a pas été rejeté ; correction du témoin sur position exacte, sans changement du delta upstream. PASS_SCOPE_M05_PATCH_ARTIFACT_EXACT_GIT_BLOBS. Pas de git apply local sur checkout complet, pas de test React/Vite, pas de compilation ni activation.
- Prochaine utilisation, uniquement en copie de construction admise et exclusive : vérifier HEAD du pin, propreté et les 2 blobs base ci-dessus, récupérer l'artefact au commit exact et vérifier git hash-object = ebc8501d88434a1666fb2207b6ec8559d328da38 ; git apply --check --index puis git apply --index, contrôler diff --cached --name-only et les 2 blobs résultats. Ne pas appliquer au checkout commun. Enregistrer identité du delta dans le reçu source du renderer ; pas de mise à jour générale.

Capacité de construction indépendante :
- Enveloppe locale chat : Node v22.16.0, pnpm absent du PATH, git présent, df /tmp 30 Gio disponibles, curl HEAD https://github.com/NousResearch/hermes-agent retourne DNS « Could not resolve host: github.com » (curl 6 imprimé ; pipeline shell global non probant). Aucun checkout source, aucune installation. Ne pas contourner le réseau.
- Lecture publique métadonnées : API Docker Hub tags/v1.0.2 et manifest officiel https://hermes-assets.nousresearch.com/releases/tag/rc.3-v1.0.2/release-candidates.json inaccessibles via outil web ; page publique tags accessible mais index historique, ne prouve pas l'artefact exact. Le chemin du manifest est confirmé par scripts/releases/stable.py blob bcc9530b9d14a5c6da09989aa60c28be0756e60e, digest attendu au tag stable déjà consigné. Aucun téléchargement, aucun jeton ni pull. PARK réemploi d'un artefact précompilé tant que taille, octets et provenance ne sont pas accessibles.
- Mac : connecteur list_sessions = No active sessions. PID 28331, terminé, lecture seule sur Mac a49046cc-94c2-4f5c-81a1-95d0fef7d4f3, horloge retournée 2026-12-13T17:47:19Z. Darwin x86_64, memsize 8589934592 octets, logicalcpu 4, df /private/tmp disponible 15402460 Kio, occupation affichée 85%. git /usr/bin/git, node /usr/local/bin/node v24.22.3, pnpm absent du PATH, corepack /usr/local/bin/corepack (non exécuté pour ne pas déclencher acquisition). Processus Node détectés par nom seul : 66766, 66780, 66461, 66475 ; aucun argument ni donnée de projet lus. Attribution et charge effective UNKNOWN ; ne pas assimiler à build M05. Aucun accès aux projets Mac, aucun téléchargement ni modification.
- Décision : Mac potentiellement utile mais toolchain native pas prête, concurrence inconnue ; aucun gain de construction démontré. AMD 1 Go chacun : capacité build non démontrée, pas de nouvel essai. ARM réservé à inférence principale et état du renderer absent lors de la précédente observation PID836431 ; pas de nouvelle interrogation identique sans signal. La voie de construction réelle exige un hôte admis, acquisition bornée de Node/pnpm et dépendances, et preuve de prise exclusive/clôture du lot initial.

BLOCK_RELAY_EXCLUSIVITY_UNPROVEN et BLOCK_M05_NATIVE_BUILD_TOOLCHAIN_MISSING restent effectifs. L'environnement local ne peut acquérir le stock ; les surfaces publiques disponibles ne délivrent pas l'artefact exact. Pas de raison de répéter fixtures, audits ou préflight distant ; prochaine action réellement utile = réconcilier la prise du lot initial (preuve de fin/libération ou exclusivité OWNER explicite), puis exécuter build natif et qualification sans nouveau détour. Autorisations de transport existantes conservées, aucune modification de main/ETAT, aucun service, aucun coût engagé. F21/F22 PARK.
