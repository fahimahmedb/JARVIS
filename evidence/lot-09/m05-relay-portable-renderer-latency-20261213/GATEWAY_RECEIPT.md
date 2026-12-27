# M05 — intégration gateway natif / renderer réel, DEV

## Exécuté
- Hermes 750c82d8c6ea29fe0d431cd71d4baef86692eb64, fixture upstream webapp_gated_sign_out_peer.py blob 3263588669a6bdb8dbdaafc3593a1a2d2c7c7caa. Raccord via HERMES_WEBAPP_DIST, sans mock du serveur, auth, WebSockets ou renderer. État de test synthétique, modèle port fermé, réseau privé lo, aucune donnée projet.
- R1 PID838865, enveloppe c01b0169c062e4e8d07f606d60173c7ec543c293, exit1 22.157s, service21.454s, mémoire209.1M, swap0, réseau0, cleanup. L'import du helper RPC appelle indirectement pytest, absent du runtime. Réparation minimale : extraction AST de la fonction RPC exacte (blob ddda02072f142e5fb13aa286ee6a3cac78acc233), sans installation ni mutation de stock.
- R2 PID838982, enveloppe cbb9a81e480143d7a828cdfeda683a9a1b3b236d, exit0 27.185s. Renderer scellé 1218 fichiers revalidés dans le bind RO, 11 ressources JS/CSS HTTP exactes (hashes dans le terminal). 
- Avant login : page 302 /login et sessions 401. Login, session, me 200. Chat et terminal de test inoffensif ouverts par WebSocket. Signout natif accepté, les deux sockets fermés 4401, client natif synthétique reste répondant. Rejeu cookie/access/refresh refusé 401, ancien ticket terminal 403. Nouveau login 200. Port loopback fermé, unité jarvis-m05-gateway-k2pnlmuy.service not-found/inactive/dead, cleanup PASS.
- Journal terminal R2 (transcription de la sortie outil, sans secrets) : [gateway-r2-terminal.log](gateway-r2-terminal.log), commit 6d1fd3919157b9383c3567d82279e52b4460eebf blob 053ef5f0be040fd0f29e8e3a3b554c82a891a706.
- Coordination #21 7677756992 / 7677761889 / 7677770958 / 7677775752 / 7677786964. Créneau ARM rendu.

## Verdict
PASS_SCOPE_M05_NATIVE_GATEWAY_RENDERER_AUTH_REVOCATION_DEV_ONLY.
Il s'agit d'une intégration native réelle sur ARM dans une enveloppe transitoire, avec scénario upstream adapté. Le bootstrap complet du daemon et son autorité réelle ne sont pas prouvés (descriptor ready synthétique dans fixture). Pas de navigation Safari/DOM réel ; les ressources sont vérifiées HTTP, pas une mesure de rendu ni latence iPhone. Pas de preuve de révocation après restauration réelle. Le terminal ouvert est un processus sleep de fixture ; l'accès terminal du produit n'est pas admis. Aucun changement de droits, Tailscale ni service permanent. Coût additionnel engagé 0 EUR (facturation/quota non vérifiés).

## Prochaine action discriminante
Revue indépendante du lot DEV et admission M03/M06 du gateway réel : endpoint explicite, consultation sans démarrage, STOP durable/autorité/quiescence et rejet des anciens credentials après restauration. Ensuite seulement ouverture temporaire privée autorisée, vérifier frontière de routes et commandes (aucun shell arbitraire, aucun projet réel non admis), recette iPhone physique C01/C10 avec OWNER, fermeture et rollback. Pas de rejeu de la construction ni de l'essai HTTPS statique sans delta.
