# M05 — revue statique des cibles tactiles et de la déconnexion

Date : 2026-12-16  
Verdict : `PASS_SCOPE_M05_TOUCH_TARGET_AND_LOGOUT_WIRING_STATIC`  
Qualification native : `NOT_QUALIFIED`  
Runtime backend : `UNKNOWN`

## Sujet exact

- Base canonique : `main` @ `ff0c245efc52ba186ef590180c3d8ddd8d38bea1`.
- Vue candidate : `dev/m05-connectivity-hint-20261216` @ `7e2d73124d8aad465b837b07a46de1e8cb9fe6b3`, blob `79d24a044cc6791640375236f1c10d30be5fd625`.
- Source-slice candidate : blob `a9c7c3ad08026dd35d0c023a43e39fdafccee2eb`, qui épingle Hermes `NousResearch/hermes-agent` commit `750c82d8c6ea29fe0d431cd71d4baef86692eb64` et le tree `apps/desktop` `7a0d09b88755d402872742604ce4459c23914601`.

## Preuves source

- Composant Button upstream au commit épinglé : `apps/desktop/src/components/ui/button.tsx`, blob `10b947df712d1278c4be6e87b250586e5161a38b`. La variante `touch` est définie par `min-h-11 min-w-11 px-3 py-2 text-sm`. C'est une borne CSS déclarée, pas une mesure de hit-area rendue ; 44 px suppose l'échelle Tailwind standard et une racine à 16 px.
- La vue candidate contient trois éléments `Button`, chacun avec `size="touch"`. Le formulaire de sortie est `method="post" action="/auth/logout"` et le bouton de déconnexion est explicitement `type="submit"`.
- Référence upstream du endpoint : `hermes_cli/dashboard_auth/routes.py`, blob `309d84f4c723cc3a838b028af668f71062c55705`, commit `750c82d8c6ea29fe0d431cd71d4baef86692eb64`. Le handler `POST /auth/logout` tente la révocation refresh/access, invalide le cache de refresh, journalise la déconnexion, efface les cookies session/PKCE et redirige vers `/login`.
- Référence upstream du contrôle cookie/origine : `hermes_cli/dashboard_auth/middleware.py`, blob `d3178caf4a6073211e63bbca012712f6702227f9`, et `hermes_cli/web_server_surface.py`, blob `9d16817952d0e4e95a19bdcda94690bb17d2fabe`. Le middleware applique les contrôles d'origine/Fetch Metadata aux écritures cookie ; la policy Webapp active `own_origin_cookie_writes`.

## Test exécuté

Vérification statique en V8 sur les contenus exacts des blobs ci-dessus : **10/10 assertions PASS**.

Assertions : commit upstream épinglé ; blob de vue exact ; trois boutons avec `size="touch"` ; variante CSS `min-h-11/min-w-11` ; formulaire POST same-origin ; bouton submit explicite ; route upstream de logout et effacement cookies ; contrôles origine du middleware ; policy Webapp own-origin ; constat que les fichiers route/middleware ne figurent pas dans la liste `FILES` du source-slice.

## Limites et décision

- Le source-slice sélectionne le tree `apps/desktop` et quelques fichiers backend, mais n'épingle pas `hermes_cli/dashboard_auth/routes.py`, `middleware.py` ni `web_server_surface.py`. La référence upstream confirme leur existence au commit 750c ; elle ne prouve pas que le backend réellement installé ou exécuté les utilise.
- `NO_CHANGE_REQUIRED` pour la variante de taille tactile : elle existe et les trois boutons l'utilisent.
- `UNKNOWN` pour le raccord effectif du logout au backend/runtime du pilote, jusqu'à vérification du code serveur exact dans une voie admise ou ajout de pins backend pertinents.
- Aucun React/Vitest, DOM, navigateur, WebKit, Safari, simulateur ou iPhone exécuté. Aucun build, service, auth, runtime, installation, déploiement, coût, permission, STOP ou activation modifié. Aucun code produit modifié ; aucune intégration ou qualification native revendiquée.
- Les quatre blocages M05 existants restent inchangés : `BLOCK_M05_BUILD_AUTHORIZED_PATH`, `BLOCK_LOCAL_BROWSER_POLICY`, `BLOCK_APPROVED_RENDERER_FIXTURE_HANDOFF`, `BLOCK_MOBILE_ENVIRONMENT_ADMISSION`.

## Prochain geste

À l'admission du renderer/fixture et de l'environnement mobile, vérifier le code backend exact du serveur utilisé pour le pilote (route, middleware, policy) avant de qualifier le bouton de déconnexion ; exécuter ensuite la recette DOM/navigateur/Safari sur les pins exacts. Ne pas contourner les blocages actuels.


## Addendum — viewport et accessibilité statique

Sources exactes, toujours au commit upstream `750c82d8c6ea29fe0d431cd71d4baef86692eb64` et dans le tree `apps/desktop` épinglé par le source-slice :
- Vue candidate blob `79d24a044cc6791640375236f1c10d30be5fd625`.
- `apps/desktop/index.html` blob `1c78f459dee3b22cf7471d8da2d882d287d19727`.
- `apps/desktop/src/styles.css` blob `cc6b8575015ddf33ceca2340a7818066b8fb0905`.

**5/5 assertions statiques supplémentaires PASS** :
1. Vue scrollable en hauteur dynamique : `h-dvh overflow-y-auto`.
2. Viewport mobile déclaré : `width=device-width, initial-scale=1.0, interactive-widget=resizes-content`.
3. Détail JSON long enveloppé : `whitespace-pre-wrap break-all`, sans dépendre d'un scroll horizontal.
4. États réseau/source annoncés par `aria-live="polite"` ; états d'erreur par `role="status"`.
5. CSS existant avec plusieurs règles `prefers-reduced-motion: reduce`.

**Limites d'accessibilité** : aucun VoiceOver, DOM ou appareil exécuté. Le bouton de divulgation expose `aria-expanded` et un libellé qui change ; `aria-controls` n'est pas présent (amélioration facultative, PARK, pas un défaut bloquant démontré). Pas de CSS explicite `safe-area-inset` ; le viewport n'active pas `viewport-fit=cover`, donc aucune disposition edge-to-edge n'est revendiquée.

Ces assertions complètent les 10 précédentes : **15/15 contrôles source positifs PASS** sur les blobs épinglés. La qualification native demeure BLOCK.
