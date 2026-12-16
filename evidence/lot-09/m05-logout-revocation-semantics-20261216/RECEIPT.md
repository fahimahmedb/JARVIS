# M05 — sémantique de révocation de la déconnexion (16 décembre 2026)

Verdict : `FINDING_SOURCE_LOGOUT_REVOCATION_BEST_EFFORT` / `NO_CHANGE_REQUIRED_TO_VIEW_WIRING` / `UNKNOWN_RUNTIME_BACKEND`.

## Sujet exact

- Base JARVIS : `main` @ `eff2cf4c40ff88b32f75545bfcef0627fe662935`.
- Contrat M05 : `docs/lot-09/05_M05_IPHONE_CONTRAT.md`, blob `b0cb2e80abe1ed6b7aa3fea95b3826ce72bc298d`, exigence R02 (expiration/révocation effective).
- Vue candidate : `dev/m05-connectivity-hint-20261216` @ `7e2d73124d8aad465b837b07a46de1e8cb9fe6b3`, blob `79d24a044cc6791640375236f1c10d30be5fd625`. Le formulaire de déconnexion POST /auth/logout et le bouton submit sont déjà consignés dans le reçu M05 touch-target, blob `6933cc3deb58b99112527f993350aa667f8724c2`.
- Source upstream Hermes : commit `750c82d8c6ea29fe0d431cd71d4baef86692eb64`.

## Sources primaires et contrôle exécuté

- `hermes_cli/dashboard_auth/routes.py`, blob `309d84f4c723cc3a838b028af668f71062c55705`, lignes 618–640.
- `hermes_cli/dashboard_auth/middleware.py`, blob `d3178caf4a6073211e63bbca012712f6702227f9`, lignes 326–354 (séquence cookie logout et refus d'origine).
- `hermes_cli/web_server_surface.py`, blob `9d16817952d0e4e95a19bdcda94690bb17d2fabe`, lignes 70–76 (policy Webapp `own_origin_cookie_writes=True`).
- `hermes_cli/dashboard_auth/refresh_singleflight.py`, blob `ce37a6c1e8ea20076f9f14876365174131f282b6`, lignes 52–70.

Cinq assertions statiques exécutées sur les contenus exacts des blobs : 5/5 PASS — (1) les exceptions de révocation provider sont interceptées et journalisées ; (2) le handler poursuit vers le redirect et l'effacement des cookies ; (3) `forget()` supprime le cache de rotation et incrémente la génération des vols en cours ; (4) le middleware peut refuser un cookie logout selon l'origine avant d'appeler la route ; (5) la policy Webapp active le contrôle d'origine propre.

## Finding et contre-exemple

Le handler tente `revoke_session(refresh_token=...)` et `revoke_access_session(access_token=...)`, mais intercepte toute exception, écrit seulement un warning et continue. Il émet ensuite l'événement LOGOUT, retourne un redirect 302 vers /login et efface les cookies. La fonction `forget(refresh_token)` ne contacte pas le provider : elle invalide les résultats de rotation mis en cache et incrémente la génération des vols concernés.

Contre-exemple de contrôle de flux : si l'appel de révocation provider échoue, le navigateur reçoit quand même le redirect et les cookies locaux sont effacés ; cette réponse ne prouve donc pas la révocation distante. Cela ne démontre pas qu'un provider échoue effectivement dans le pilote, ni que toutes les déconnexions échouent. Cela interdit seulement d'assimiler le 302 ou l'effacement local à une révocation confirmée.

## Portée et décision

- `NO_CHANGE_REQUIRED_TO_VIEW_WIRING` : le POST same-origin et le contrôle d'origine du cookie sont présents dans les sources candidates épinglées.
- `UNKNOWN_RUNTIME_BACKEND` et révocation distante non confirmée : le source-slice et le reçu statique ne prouvent pas que le backend réellement installé utilise ces blobs ; aucun résultat de révocation n'est renvoyé au client.
- Aucun test provider/runtime, HTTP, navigateur, DOM, React/Vitest, WebKit/Safari, simulateur ou iPhone exécuté. Aucun credential, service, installation, déploiement, permission, STOP, coût ou code produit modifié.
- Les quatre BLOCK M05 restent inchangés : `BLOCK_M05_BUILD_AUTHORIZED_PATH`, `BLOCK_LOCAL_BROWSER_POLICY`, `BLOCK_APPROVED_RENDERER_FIXTURE_HANDOFF`, `BLOCK_MOBILE_ENVIRONMENT_ADMISSION`.

Prochain geste : après admission réelle du backend de pilote, épingler et vérifier le handler/middleware/policy effectivement servis, puis qualifier explicitement le résultat d'une révocation réussie et d'un échec provider ; ne pas déduire le succès distant du redirect.