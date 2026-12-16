# M05 — logout cross-provider token fan-out (16 décembre 2026)

Verdict : `FINDING_CROSS_PROVIDER_LOGOUT_TOKEN_FANOUT_IF_MULTI_PROVIDER_CONFIGURED` / `BLOCK_PROVIDER_SCOPE_CONFIDENTIALITY_GUARANTEE` / `UNKNOWN_ACTIVE_PROVIDER_SET` / `PARK_RUNTIME_LOGOUT`.

## Objet et exigence

M05-R02 exige que l'identité et la session soient contrôlées côté serveur, que l'expiration/révocation soient effectivement appliquées et qu'une session révoquée ne retrouve jamais un droit. Contrat JARVIS : `docs/lot-09/05_M05_IPHONE_CONTRAT.md`, blob `b0cb2e80abe1ed6b7aa3fea95b3826ce72bc298d`.

Le constat porte sur le source upstream Hermes épinglé au commit exact `750c82d8c6ea29fe0d431cd71d4baef86692eb64` (NousResearch/hermes-agent, v1.0.2), pas sur un runtime JARVIS observé.

## Sources primaires vérifiées

- `hermes_cli/dashboard_auth/routes.py`, blob `309d84f4c723cc3a838b028af668f71062c55705`, `auth_logout` lignes 618–640 : lit les cookies AT/RT, parcourt `list_providers()` si un jeton existe, transmet le même RT et AT à chaque provider, puis seulement ensuite lit `request.state.session` pour l'audit et efface les cookies. Aucun dispatch selon le provider de la session.
- `hermes_cli/dashboard_auth/registry.py`, blob `082f3731e315bc20f5331aec175af8bac34d17c5`, `register_provider` ligne 43 et `list_providers` ligne 62 : registre multi-provider ; la liste retourne tous les providers du scope effectif.
- `plugins/dashboard_auth/basic/__init__.py`, blob `5e430a38fb680b2d18b9e849af1c408bccadb51e` : `BasicAuthProvider.revoke_session` ligne 220 vérifie/révoque localement un jeton HMAC ; `_settings` ligne 345 et `register` ligne 401 activent ce provider à partir de `dashboard.basic_auth` / variables `HERMES_DASHBOARD_BASIC_AUTH_*`.
- `plugins/dashboard_auth/self_hosted/__init__.py`, blob `20102c313721a5127245a24c132fae0ea9341e88` : `SelfHostedOIDCProvider.revoke_session` ligne 124 récupère le document de découverte, puis envoie `refresh_token` dans le champ `token` à l'endpoint de révocation OIDC découvert ; `_settings` ligne 295 et `register` ligne 320 activent ce provider à partir de `dashboard.oauth.self_hosted.{issuer,client_id}` / variables `HERMES_DASHBOARD_OIDC_*`.
- `plugins/dashboard_auth/_shared.py`, blob `fbdeecb7005061120c9b47d875d0d121630423ca`, ligne 154–171 : le helper commun construit puis enregistre chaque provider configuré.
- `hermes_cli/dashboard_auth/cookies.py`, blob `4e3bfee0f5e090f0f502ac2e079e9f633a1a6a5e` : `hermes_session_provider` est documenté comme indice de routage non secret. La route logout ne lit pas `read_session_provider`.
- `hermes_cli/dashboard_auth/middleware.py`, blob `d3178caf4a6073211e63bbca012712f6702227f9`, lignes 326–354 : le chemin `cookie_logout` est laissé passer avant la vérification normale de session ; le route handler peut donc ne pas disposer d'un `request.state.session` vérifié.
- Documentation Hermes `apps/docs/content/en/user-guide/features/webapp-auth.md`, blob `9551c22684b044135996867f644bf62479b0dd0b`, ligne 504 : plusieurs providers peuvent être enregistrés côte à côte.

## Finding et contre-exemple conditionnel

Si Basic et Self-hosted OIDC sont tous deux configurés dans le même scope effectif, et si la discovery OIDC réussit avec un `revocation_endpoint` non vide, un logout portant le refresh token d'une session Basic parcourt les deux providers. Le provider Basic tente sa révocation locale ; le provider Self-hosted OIDC reçoit ensuite le même RT. **Seulement si** la discovery réussit et annonce un `revocation_endpoint` non vide, il transmet ce RT à cet endpoint ; sinon il retourne sans POST. `revoke_access_session` reste le no-op par défaut hérité du protocole : la transmission externe démontrée ici concerne le RT, pas l'AT.

Même si l'IdP rejette un jeton étranger, la transmission a déjà eu lieu. Le problème est donc une divulgation inter-provider conditionnelle, pas seulement un échec de révocation. Le même dispatch expose aussi les jetons aux autres providers enregistrés qui implémenteraient une révocation distante.

Le code n'utilise ni `sess.provider` ni le cookie de routage pour limiter la boucle. Le cookie provider est documenté comme non secret et ne constitue pas, seul, une preuve fiable de l'émetteur du jeton.

## Faits, déductions et inconnues

- Fait source : la route transmet les mêmes valeurs AT/RT à tous les providers retournés par `list_providers()`.
- Fait source : Basic et Self-hosted OIDC ont des surfaces de configuration et d'enregistrement distinctes ; le registre et la documentation permettent plusieurs providers côte à côte.
- Déduction conditionnelle : si les deux providers sont effectivement enregistrés, un refresh token Basic peut être envoyé à l'endpoint OIDC configuré.
- UNKNOWN : ensemble de providers réellement actifs dans l'installation JARVIS/Hermes ; aucune configuration, variable d'environnement, secret, session ou journal runtime n'a été lu.
- NON_EXECUTED : aucun test provider, HTTP, endpoint de révocation, navigateur, DOM, WebKit/Safari, simulateur ou iPhone. Aucun vrai jeton ni réseau IdP utilisé.

## Correction minimale proposée — sans patch dans ce lot

1. Révoquer auprès du seul provider lié de manière fiable à la session/au jeton vérifié.
2. Pour une session expirée où aucun `Session` vérifié n'est présent, résoudre l'émetteur via une association serveur fiable ; ne pas faire confiance au seul cookie de routage non secret.
3. Si cette association n'est pas disponible, effacer localement les cookies et exposer la révocation distante comme `UNKNOWN`, plutôt que diffuser le secret à tous les providers.
4. Ajouter un test synthétique multi-provider qui prouve qu'un jeton Basic n'est jamais remis au provider OIDC, puis les cas nominaux/échec de révocation pour le provider propriétaire.

## Impact sur la vue M05 candidate — contrôle de portée

- Vue relue au blob exact `79d24a044cc6791640375236f1c10d30be5fd625`, branche `dev/m05-connectivity-hint-20261216` @ `7e2d73124d8aad465b837b07a46de1e8cb9fe6b3`, lignes 138–159.
- La vue affiche explicitement la fraîcheur `UNKNOWN` et la connectivité comme indication locale ; le bouton `Se déconnecter` soumet `POST /auth/logout` et suspend le lecteur. Aucun libellé ne prétend que la révocation distante a réussi.
- Décision pour ce seam : `NO_CHANGE_REQUIRED_TO_VIEW_WIRING`. Le défaut constaté est dans le dispatch serveur de révocation, pas dans la copie UI actuelle. Aucun test DOM/React/navigateur n'a été exécuté ici ; ce contrôle est une lecture source seule et ne qualifie pas le client natif.

## Décision et limites M05

- `BLOCK_PROVIDER_SCOPE_CONFIDENTIALITY_GUARANTEE` : aucune garantie de confidentialité du token entre providers tant que le dispatch n'est pas corrigé/qualifié.
- `UNKNOWN_ACTIVE_PROVIDER_SET` : aucune fuite réelle ni configuration multi-provider active affirmée.
- `PARK_RUNTIME_LOGOUT` : ne pas tester avec des credentials ou endpoints réels ; le runtime effectif reste non admis.
- M05 ne modifie pas le code upstream Hermes dans ce lot. Le finding doit être remis au propriétaire du backend/auth ; l'interface ne doit pas présenter un redirect 302 ou l'effacement des cookies comme preuve de révocation distante.
- Aucun changement de code produit, service, auth, permission, STOP, coût, installation, déploiement, Oracle, Quant ou activation. Les quatre BLOCK M05 restent inchangés ; C2 reste STOP/NON_EXECUTED.

Référence de challenge Transverse : issue JARVIS #21, commentaire `7756913897`.