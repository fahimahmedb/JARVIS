# M05 — challenge transverse de la portée de révocation au logout

Date : 16 décembre 2026

**Verdict :** `FINDING_CROSS_PROVIDER_LOGOUT_TOKEN_FANOUT_IF_MULTI_PROVIDER_CONFIGURED` / `BLOCK_PROVIDER_SCOPE_CONFIDENTIALITY_GUARANTEE` / `UNKNOWN_ACTIVE_PROVIDER_SET` / `PARK_RUNTIME_LOGOUT`.

## Identités et périmètre

- Dépôt JARVIS : `fahimahmedb/JARVIS`.
- Main observé à l'ouverture du lot : `0c5d81ee1cedcb9c89017825e8e235b725b1bd4a`.
- Branche de reçu M05 : `m05/logout-revocation-semantics-20261216` @ `3f2fbaa9c6b7a441d1fc2a8dcc1ee640b1b49a66`.
- Reçu M05 existant : blob `f2b0b49f0df3db49d8c2f831b40c23b348422108`, verdict `FINDING_SOURCE_LOGOUT_REVOCATION_BEST_EFFORT`.
- Contrat M05 : `docs/lot-09/05_M05_IPHONE_CONTRAT.md`, blob `b0cb2e80abe1ed6b7aa3fea95b3826ce72bc298d`, exigence R02.
- Source Hermes examinée : dépôt `NousResearch/hermes-agent`, commit `750c82d8c6ea29fe0d431cd71d4baef86692eb64`.

## Finding

Dans `hermes_cli/dashboard_auth/routes.py`, `auth_logout` lit les cookies access/refresh, puis exécute `for provider in list_providers()` et transmet le même `refresh_token` à chaque `provider.revoke_session(...)`. Le même schéma s'applique à l'access token. La session authentifiée (`sess.provider`) n'est consultée qu'après la boucle pour l'audit. La route n'importe ni n'utilise `read_session_provider`.

Ce fan-out est matériel car :

1. `registry.list_providers()` retourne **tous** les fournisseurs enregistrés ; `list_session_providers()` est une fonction distincte.
2. Les plugins Basic et Self-hosted OIDC ont des conditions d'enregistrement indépendantes : Basic requiert ses identifiants locaux ; Self-hosted requiert issuer + client_id. La registry accepte plusieurs noms distincts.
3. Le cookie `hermes_session_provider` est documenté comme un indice de routage destiné à éviter qu'un refresh token soit remis au mauvais fournisseur.
4. `SelfHostedOIDCProvider.revoke_session` prend le refresh token reçu, récupère l'endpoint de révocation OIDC et le transmet dans le corps HTTP sous `token`, avec `token_type_hint=refresh_token` et le `client_id` du fournisseur.

**Contre-exemple conditionnel :** si Basic et Self-hosted OIDC sont enregistrés simultanément et qu'un utilisateur est connecté via Basic, le logout transmet son refresh token Basic au endpoint de révocation du fournisseur OIDC Self-hosted. Le fait que l'IdP rejette ensuite ce token ne retire pas le fait qu'il l'a reçu.

Le mécanisme actuel est explicitement « best effort revoke on every provider » ; ce finding porte sur la confidentialité et le mauvais routage du jeton, pas seulement sur le succès/échec de révocation.

## Correction minimale proposée

- Quand `request.state.session` est disponible et vérifiée, cibler uniquement `sess.provider`.
- Sur le chemin cookie logout qui contourne la vérification de session pour permettre la sortie après expiration, résoudre le fournisseur à partir d'une association serveur fiable. Le cookie provider peut être un indice, pas une autorité non vérifiée.
- Si l'identité du fournisseur n'est pas résoluble de manière fiable, ne pas diffuser les secrets à tous les fournisseurs : effacer les cookies locaux et consigner que la révocation distante n'est pas confirmée.
- Séparer les tentatives de révocation refresh/access dans des blocs d'erreur indépendants, afin qu'une exception du premier appel ne supprime pas la tentative du second.

## Limites / qualification

- `UNKNOWN_ACTIVE_PROVIDER_SET` : la configuration réelle du backend M05 et le nombre de fournisseurs effectivement enregistrés ne sont pas connus. Le finding est conditionnel à plusieurs fournisseurs, dont un fournisseur de révocation externe.
- Source upstream uniquement : le reçu M05 précise que ces blobs ne prouvent pas que le backend réellement installé utilise cette version.
- Revue statique seulement. Aucun test runtime exécuté dans ce lot ; aucun jeton réel, endpoint OIDC, réseau, navigateur, compte, credential ou provider contacté.
- Aucun changement sur le code Hermes, la branche M05, PR, main ou ETAT.md. Aucun déploiement, activation, permission, STOP ou coût modifié.

**Suite :** M05 doit challenger ce routage et confirmer le provider set réellement admis. Ne pas traiter un logout local comme preuve de révocation distante ; ne pas tester avec des jetons réels avant admission explicite.