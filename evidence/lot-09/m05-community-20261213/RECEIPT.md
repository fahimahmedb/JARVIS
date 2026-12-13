# M05 — appui communautaire, authentification native et révocation (2026-12-13)

## Décision et périmètre
REUSE.md lu sur main a1e2763b5ccc102825c7e934fe3c6c52cdbcc7e0, blob 5149f130d0ee86eb2fcb8920c1b5725afd8430ae, section « Appui communautaire ciblé ». Réemploi du navigateur/Webapp Hermes derrière transport privé ; Tailscale Serve ou WireGuard restent des candidats de transport, jamais Funnel/bind public. Client iOS tiers et PWA supplémentaire PARK. Pas de nouveau runtime, pas d'installation. Le pilote de consultation L09A déjà livré n'est pas rejoué.

## Sources natives et expérimentation
Pin Hermes 750c82d8c6ea29fe0d431cd71d4baef86692eb64. Extraits vérifiés avant exécution :
- hermes_cli/web_server_boundary.py : blob 4cd1aee5a80170aa921783e00edf5d9dff870bd4, lignes 106–224, SHA256 37bad4fe17e4a708414bac4595d347616f2f5b72f236596067ba131306672cda.
- plugins/dashboard_auth/basic/__init__.py : blob 5e430a38fb680b2d18b9e849af1c408bccadb51e, lignes 35–288, SHA256 ec9f848b1a4cc34d8398d0364d144711f117d39d531d119ce9c703a8fb79e618.
- plugins/dashboard_auth/_shared.py : blob fbdeecb7005061120c9b47d875d0d121630423ca, lignes 81–118, SHA256 78611a8e931644f3bacf98e08247f3cd79b5c770950287f5758dfffea039691e.
- hermes_cli/dashboard_auth/ws_tickets.py : blob e7b1098c7308d431aa03309c071700dcdd9cd3b2, SHA256 c0a1a63623df7c7291d06a85c18f583ab112fa8b73ccc6359bbdbbd938f376a7.
- hermes_cli/browser_credential.py : blob c7580598b1ec49fc30ddb275d7307d40fcc3e178, SHA256 0de1f99f8da2bd446dee2b21004038be73f06e7cee5765a77527a4363ae62597.
- hermes_cli/web_session_sockets.py : blob bd8ae0ec6a2ae673e2a40cb3bf6d9d01e56b5ea5, lignes 116–199, SHA256 dc5acf7bdfc4ab2b905cd2a0c19715148ef6fc14f26eaa585cdc955ab305a591.

Les bancs utilisent ces fonctions natives et des adaptateurs synthétiques pour le reste du framework, sans lancer Hermes, son modèle ou un projet. Pour reproduire, reconstituer les extraits exacts du pin avec les noms et empreintes exigés par les scripts ; exécuter dans un scratch isolé. Commandes exécutées :
- env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp/m05-community PYTHONDONTWRITEBYTECODE=1 python /tmp/m05-community/m05_native_auth_probe.py --extracts /tmp/m05-community : Python système 3.13.5, 10/10, 1,628 s, exit 0.
- Premier essai signout : ModuleNotFoundError websockets (interpréteur système choisi par PATH), aucun test exécuté. Correction : interpréteur venv déjà présent, aucune installation.
- env -i PATH=/opt/pyvenv/bin:/usr/local/bin:/usr/bin:/bin HOME=/tmp/m05-community PYTHONDONTWRITEBYTECODE=1 /opt/pyvenv/bin/python /tmp/m05-community/m05_native_signout_probe.py --extracts /tmp/m05-community : websockets 16.0, 4/4, 0,086 s, exit 0, vraies connexions TCP WebSocket loopback éphémères, arrêt du serveur attendu.

## Résultats
PASS_SCOPE_M05_NATIVE_AUTH_FIXTURES : gate loopback derrière URL HTTPS non-loopback, refus hôte étranger, authentification Basic locale, expiration et refresh, révocation persistée et refus après recréation du fournisseur, ticket à usage unique et concurrence (1 succès sur 16). Contre-exemples : exemption Desktop avec jeton provisionné ; restauration de l'ancien fichier de révocations puis recréation du fournisseur réadmet un ancien jeton ; révocation du fournisseur seule n'invalide pas un ticket déjà émis. Rotation de clé native sur restauration : anciens access/refresh rejetés et nouvelle connexion acceptée. Ne pas restaurer la clé de signature d'une sauvegarde ; tenir le listener fermé et renouveler clé et génération avant réouverture. Ce raccord à la restauration réelle reste à vérifier.

PASS_SCOPE_M05_NATIVE_SIGNOUT_WEBSOCKET_FIXTURES : réemploi de browser_credential.rotate, ticket_refusal, track, close_all ; connexion navigateur liée fermée code 4401, ancien ticket refusé après rotation, nouveau ticket accepté, connexion synthétique non liée maintenue, ticket d'un autre socket refusé, connexion trackée tardivement après rotation fermée. Il ne faut donc pas créer un second mécanisme de révocation. Le control verb webapp-sign-out (gateway/webapp_listener.py blob 9263a6d1753c366f5fb8705693e5037dea95f8ac) utilise cette rotation ; webapp_sign_in.py blob 903e029f625e8b21d727a7b226fa4066090dc6b6. Tests upstream complets examinés, non exécutés : tests/gateway/test_webapp_gated_sign_out.py 167a2e31ce96349af1929a8c9ee43b2b6a92d042 et tests/hermes_cli/test_webapp_sign_out_sockets.py 32ddf0305d545a87d957e22a98692729324fe16d. 14 tests ciblés réussis, pas une recette gateway, HTTP login/cookies, restauration produit ni iPhone.

## Transport et obstacle réel
Oracle device 8ceea4d9-4c05-4e47-8030-07f293642676, PID827503 terminé, lecture seule uid1001 :
```
M05_TRANSPORT_CAPABILITY_READ_ONLY 1001
tailscale NOT_ON_PATH
tailscaled NOT_ON_PATH
wg NOT_ON_PATH
wg-quick NOT_ON_PATH
ssh PRESENT
node PRESENT
pnpm NOT_ON_PATH
/usr/bin/tailscale NOT_PRESENT_OR_INACCESSIBLE
/usr/sbin/tailscaled NOT_PRESENT_OR_INACCESSIBLE
/usr/bin/wg NOT_PRESENT_OR_INACCESSIBLE
/usr/bin/wg-quick NOT_PRESENT_OR_INACCESSIBLE
/dev/net/tun PRESENT
END_NO_MUTATION
```
Présence de TUN ne prouve pas les droits ; absence dans les chemins testés ne prouve pas absence globale. Accès SSH M01 distinct d'un accès Safari authentifié. Stock renderer : EACCES uid1001 déjà constaté PID820284 ; aucun rejeu, aucun sudo. BLOCK_M05_RENDERER_STOCK_ACCESS ; BLOCK_M05_PRIVATE_TRANSPORT_NOT_ADMITTED. Aucun coût engagé, aucun compte créé, aucune exposition ni accès Quant ; état Quant et facture globale non mesurés.

## Suite utile (non exécutée)
Opérateur déjà habilité à jarvis-qual : fournir inventaire exact du renderer natif et preuve de provenance ; vérifier configuration HERMES_WEBAPP_DIST éventuelle, apps/desktop/dist-webapp/index.html, manifeste et marqueur stale, sources/build du pin, stock préparé. Si artefact conforme, appliquer garde existante tools/m05_renderer_preflight.mjs. Ne pas contourner l'EACCES ni élargir les droits. Ensuite session native Basic d'un seul propriétaire, listener loopback et webapp.public_url HTTPS privée (gateway/run_api.py b3511cf4acbc8046bee7b0bf4fdda1993169f6a6), sans exemption Desktop ; transport privé admis séparément. Raccorder le vrai gateway et exécuter tests natifs d'auth, fermeture et restauration, puis consultation réelle Safari iPhone avant chat/STOP. F21/F22 PARK. Aucun changement de critères INT/R/C.

## Identités des livrables
- m05_native_auth_probe.py : 2e156c59edcd8120d1926f12ed490cc3f361e304
- m05_native_signout_probe.py : cd6ef5736b5a6cdee7443a376c13b95739a203e7
- auth.log : 875c6f9f17c94e9e45bf29997396b2b7fca9edf6
- signout-red.log : 1902d21d976eb89c8465871457c0d82a3da764c4
- signout.log : 34488b3cce0fcccecf875de02aaeb0992038ee73
