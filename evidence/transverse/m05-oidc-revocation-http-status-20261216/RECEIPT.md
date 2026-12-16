# TRANSVERSE — statut HTTP ignoré pendant la révocation OIDC

Date : 2026-12-16

**Verdict :** `FINDING_OIDC_REVOCATION_NON2XX_STATUS_IGNORED` / `PASS_SCOPE_SOURCE_FRAGMENT_HTTP_MOCK` / `BLOCK_R02_EFFECTIVE_REMOTE_REVOCATION_CLAIM` / `PARK_REAL_IDP_AND_RUNTIME`.

## Réconciliation et pins

- Base evidence-only : `main` JARVIS @ `6aee1a2cd23e6bf9e78dd284738a64a2389c86ce`. Relecture postérieure : `main` @ `e19111e5f3bd258a8cf0d0000b50e94711a7d01f` ; le delta observé corrige le reçu de parité PR94, sans modifier les sources Hermes examinées.
- Contrat M05 R02 : `docs/lot-09/05_M05_IPHONE_CONTRAT.md`, blob `b0cb2e80abe1ed6b7aa3fea95b3826ce72bc298d`. Il exige expiration/révocation effectivement appliquées et qu'une session révoquée ne retrouve jamais un droit après restauration.
- Source Hermes épinglée au commit `750c82d8c6ea29fe0d431cd71d4baef86692eb64`, vérifiée via le miroir récupérable `rudrakshagrwal-maker/hermes-ra` avec les mêmes blobs que le reçu M05 : route `hermes_cli/dashboard_auth/routes.py` blob `309d84f4c723cc3a838b028af668f71062c55705`; provider `plugins/dashboard_auth/self_hosted/__init__.py` blob `20102c313721a5127245a24c132fae0ea9341e88`; interface `hermes_cli/dashboard_auth/base.py` blob `c976323d003411f00ce95d2be9e392a94c80565d`; middleware blob `d3178caf4a6073211e63bbca012712f6702227f9`; cache `refresh_singleflight.py` blob `ce37a6c1e8ea20076f9f14876365174131f282b6`; tests `tests/plugins/dashboard_auth/test_self_hosted_provider.py` blob `653fa9db903a467e9d3227ff44b397bcc29a8293`.
- Reçu M05 source-level existant : branche `m05/logout-revocation-semantics-20261216` @ `3f2fbaa9c6b7a441d1fc2a8dcc1ee640b1b49a66`, reçu blob `f2b0b49f0df3db49d8c2f831b40c23b348422108`. Addendum M05 #7757045557 correctement limité : SelfHostedOIDC transmet le refresh token au endpoint découvert ; `revoke_access_session` est no-op par défaut et n'est pas une révocation distante d'access token.

## Finding source-level

- `SelfHostedOIDCProvider.revoke_session` vérifie la présence du refresh token et du `revocation_endpoint`, puis appelle `httpx.post(...)`. La valeur de retour n'est ni conservée ni inspectée : aucun `status_code`, `is_error` ou `raise_for_status`. Seules les exceptions Python sont attrapées et journalisées en DEBUG ; la méthode retourne `None` dans les deux cas.
- Un `httpx.Response` HTTP 503 ou 302 n'est pas une exception levée par `httpx.post` par défaut. La méthode considère donc silencieusement le POST comme terminé même si le serveur refuse ou échoue.
- La route logout ne reçoit aucun résultat structuré ; après le retour du provider, elle continue `forget_refresh`, l'événement `LOGOUT`, le redirect 302 et l'effacement des cookies. Le cache local invalidé n'est pas la révocation du refresh token côté IdP.
- Le test amont `test_self_hosted_provider.py` possède un titre de section `refresh_session + revoke_session`, mais aucun test `revoke_session` dans le fichier épinglé.

## Challenge indépendant exécuté

- Reproduction isolée du corps exact de `revoke_session` épinglé, avec discovery synthétique et `httpx.post` mocké ; aucune requête réseau ni credential réel.
- Environnement observé : CPython `3.13.5`, HTTPX `0.28.1`.
- Réponse HTTP 503 : `is_error=True`, POST appelé une fois, méthode retourne `None`, aucun log ; un appel explicite `raise_for_status()` aurait levé `HTTPStatusError`.
- Réponse HTTP 302 : POST appelé une fois, méthode retourne `None`, aucun log ; la redirection n'est pas suivie par ce code.
- Résultat : `PASS_OIDC_REVOCATION_NON2XX_STATUS_IGNORED`. Script SHA-256 `e99efab90d747b35cbaa2adde12a3dd8412c5667911b5b7c53571ba91e94d855`; journal SHA-256 `d89911e16974dc58b64bd8bdaa3fc5291dd17d38f9882a6c9b114935463dfd53`.

## Portée, décision et limites

- Condition du finding : provider SelfHostedOIDC actif, discovery réussie, endpoint de révocation annoncé, réponse IdP non-2xx. Cela ne prouve pas qu'un IdP réel a échoué ; cela prouve que cette réponse ne peut pas être détectée par le code épinglé.
- Le logout local doit continuer à effacer les cookies même si l'IdP est indisponible. Correction minimale à décider par M05 : conserver la réponse, classifier le statut, retourner un résultat de révocation structuré et le consigner dans l'audit/état de session comme `failed/pending`, sans annoncer une révocation distante effective et sans bloquer la déconnexion locale.
- Ne pas prétendre que `revoke_access_session` est distant pour SelfHostedOIDC : l'interface de base le définit no-op par défaut. La portée ici est le refresh token OIDC.
- Aucun vrai IdP, compte, token, réseau, navigateur, runtime, iPhone, gateway, service, Oracle ou Quant utilisé. Aucun code Hermes/JARVIS, PR, `main`, `ETAT.md`, permission, STOP, coût, installation, déploiement ou activation modifié. M05 conserve la propriété du correctif et de la qualification.

## Artefacts

- `test_oidc_revoke_http_status.py` — Git blob `df9c515fba6d2b9aad1dad3955f0ca8ca41edfad`.
- `TEST.log` — Git blob `a9b590cb745a32570eb33169557c5cb4e90b771a`.
- `SHA256SUMS` — empreintes SHA-256 du script et du journal.
