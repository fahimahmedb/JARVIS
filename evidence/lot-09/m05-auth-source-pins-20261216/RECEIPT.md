# M05 DEV — épinglage des sources backend logout dans le source-slice

Date : 2026-12-16  
Décision : `PASS_SCOPE_M05_AUTH_SURFACE_SOURCE_PINS_DEV` / `NOT_STAGED` / `NOT_NATIVE_QUALIFICATION`.

## Identité et base

- Branche evidence-only : `dev/m05-auth-source-pins-20261216`.
- Base exacte : `cd93b92726967176acaf8b21e164db1eb5bcfa2e` (`dev/m05-native-terminal-boundary-20261213`).
- Hermes upstream : `NousResearch/hermes-agent` @ `750c82d8c6ea29fe0d431cd71d4baef86692eb64`.
- Source-slice initial : blob `a9c7c3ad08026dd35d0c023a43e39fdafccee2eb`.
- Test initial : blob `3bc148be495d8467bd801458ab2f06d2d61e3ddb`.
- Source-slice modifié : blob attendu `351bb615e620c1f4a6a769751c452bb48aa1bded`.
- Test modifié : blob attendu `0f1c1852a3128b16c901c8fe53672a1315bd31be`.

## Correction minimale

Le manifeste `FILES` épingle désormais six fichiers du chemin d'authentification/logout, tous récupérés au commit Hermes exact :

| Fichier | Blob | Octets |
|---|---|---:|
| `hermes_cli/dashboard_auth/routes.py` | `309d84f4c723cc3a838b028af668f71062c55705` | 37 397 |
| `hermes_cli/dashboard_auth/middleware.py` | `d3178caf4a6073211e63bbca012712f6702227f9` | 23 327 |
| `hermes_cli/web_server_surface.py` | `9d16817952d0e4e95a19bdcda94690bb17d2fabe` | 5 427 |
| `hermes_cli/dashboard_auth/cookies.py` | `4e3bfee0f5e090f0f502ac2e079e9f633a1a6a5e` | 13 929 |
| `hermes_cli/dashboard_auth/refresh_singleflight.py` | `ce37a6c1e8ea20076f9f14876365174131f282b6` | 6 012 |
| `hermes_cli/dashboard_auth/request_utils.py` | `aa4085c9b64efb56fbdd04c62e28f38c44e7995c` | 8 079 |

Le total ajouté est de 94 171 octets. Les constantes attendues deviennent 6 749 fichiers et 81 612 468 octets, soit une marge calculée de 13 387 532 octets sous le plafond de 95 000 000 octets.

## Vérification exécutée

Environnement : CPython 3.13.5, scratch local isolé.

- `python3 -I -m py_compile m05_source_slice.py test_m05_source_slice.py` : exit 0.
- Deux nouveaux tests seulement exécutés : 2/2 PASS.
  - présence des six pins, compte, taille et plafond ;
  - extraction d'un fichier backend imbriqué via la liste explicite `FILES`, avec vérification de son blob.
- Les huit tests historiques n'ont pas été rejoués.
- SHA-256 du résultat ciblé : `a5266021a693e19bdeafe871312d865777eaa2d49f989c6e2d3e5fd4bf30a0e6`.
- SHA-256 de la sortie py_compile : `0858511e5820c11277b4e59e0671df4cdd9fe516812ef658845d63c8649e1dbf`.
- Résumé conservé dans `RESULT_SUMMARY.log`, SHA-256 `f94ce7634567f61dc81ca78250a784f82a262da76444d317ae7a66f3c704c7ac`.

L'environnement Python a émis un avertissement de warmup spreadsheet `artifact_tool` sur stderr au démarrage ; les deux processus ont néanmoins rendu exit 0, sans diagnostic de compilation ni échec de test.

## Limites

- Aucun tar Hermes réel ouvert, aucune extraction ou staging réel exécuté.
- Aucun build, renderer, React/Vitest, DOM, WebKit/Safari, simulateur ou iPhone exécuté.
- Les pins couvrent ces six surfaces sources directes ; ils ne démontrent ni la fermeture complète de leurs dépendances ni que le backend réellement installé/exécuté utilise ces blobs.
- Le runtime backend du logout demeure UNKNOWN.
- Aucun serveur, authentification, session, permission, service, workflow, coût, installation, déploiement, activation, Oracle ou Quant modifié.
- Aucun changement de `main`, `ETAT.md`, PR94 ou des STOP. Les quatre BLOCK M05 et C2 restent inchangés.

## Prochain geste

Après admission distincte du chemin de build et des contrôles renderer/mobile, réutiliser ce manifeste pour le staging isolé autorisé ; vérifier les six blobs réels lors de l'extraction. Ne pas rejouer le bootstrap ni contourner EACCES.
