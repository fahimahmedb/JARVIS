# M05 — Préqualification documentaire du moteur Safari iOS

Date : 2026-12-15  
Statut : PASS_SCOPE_DRIVER_COMPATIBILITY_DOCUMENTATION_ONLY  
Consommateur : M05 / smoke Safari iOS manuel, après handoff renderer + fixture admis.

## Portée

Ce reçu prépare uniquement le choix de versions pour le smoke Safari iOS déjà cadré. Il ne crée ni workflow, ni driver installé, ni runner, ni simulateur, ni session Safari. Aucun dispatch, aucune dépense, aucun accès hôte ou projet, aucun transfert protégé.

## Snapshot public du runner

Source primaire : `actions/runner-images`, commit `106c7fdcaabe811e1d729457a761ca9ffe17d01e`, fichier `images/macos/macos-15-Readme.md`, blob `9b258ecc506b5730db664c4418d3a9d24a458033`.

Le README de l'image `macos-15` indique :
- macOS 15.8.3 (24H241) ;
- image `20261207.0896.2` ;
- Node.js 22.23.2 ;
- Xcode 26.3 installé, mais Xcode 16.4 reste le défaut ;
- runtime Simulator iOS 26.2 installé.

Conséquence : le futur job devra sélectionner explicitement Xcode 26.3, puis relire `xcode-select -p`, `xcodebuild -version`, `node --version` et le numéro réel de l'image. Le label `macos-15` est mutable ; ce snapshot documentaire ne garantit pas la version au dispatch.

La liste des simulateurs préinstallés publiée pour iOS 26.2 ne contient pas iPhone 14 Pro Max. Cela ne démontre pas que le type de périphérique est absent du registre Xcode. Au runner seulement, lire `xcrun simctl list devicetypes`, `xcrun simctl list runtimes available` et `xcrun simctl list devices available`. Créer un simulateur uniquement si le type exact iPhone 14 Pro Max et le runtime iOS 26.2 sont disponibles. Sinon : BLOCK, sans substitution par iPhone 16 Pro Max et sans téléchargement de runtime.

## Paire de versions candidate

| Composant | Version exacte | Identité source |
|---|---|---|
| Appium Server | 4.1.0 | tag `appium@4.1.0`, commit cible `fb6c3ddb868359dc04b215db7fa887b27ea86058`, package blob `8f5fa49752dedd3463cc3af2092adc358901b9c0` |
| XCUITest Driver | 13.10.1 | tag `v13.10.1`, commit `85baf83b3b310db6c30cdaca8160942f14f2fd72`, package blob `85e05c7d56b6745139d2124eabd404dbb2d002b1` |

Constats des manifestes exacts :
- Appium 4.1.0 exige Node `^22.22.2 || ^24.15.0 || >=26.0.0`.
- XCUITest Driver 13.10.1 déclare peer dependency Appium `^4.0.0` et le même intervalle Node.
- Node 22.23.2 annoncé par le snapshot macOS satisfait les deux contraintes.
- XCUITest Driver 13+ nécessite Appium 4.

Matrice officielle XCUITest Driver, fichier `docs/getting-started/system-requirements.md`, blob `ac2724cf7a8321fc3cfbec2444c82cef40ddfaab` :
- iOS 26.0–26.3 : driver >=9.5.0 ;
- support Xcode 26.0+ : driver >=12.12.5 ;
- driver >=13.0.0 : Appium 4.

La paire Appium 4.1.0 + XCUITest 13.10.1 est donc compatible sur le papier avec Node 22.23.2, Xcode 26.3 et iOS 26.2. Le document des capacités, blob `bdbdef8ca3b04758b2d878c1d2554fe73fcec76a`, confirme le mode Safari via `browserName=safari` et `appium:automationName=xcuitest`, avec sélection explicite du périphérique et de sa version.

## Contre-exemples et limites

- Ne pas utiliser automatiquement cette paire avec iOS 18.5 : la matrice officielle classe iOS 18.0–18.x comme pleinement supporté par les drivers 7.24.15–12.12.4 ; les versions plus récentes sont indiquées « latest (not tested) ». Le présent choix cible iOS 26.2 uniquement.
- Ne pas laisser Xcode 16.4 par défaut : le driver retenu requiert une validation sur Xcode 26.0+ pour le support complet documenté.
- Le nom de modèle absent de la liste des simulateurs préinstallés n'est pas une preuve d'absence du type Xcode ; seule la sortie runtime `simctl list devicetypes` tranchera.
- Les versions directes sont épinglées ; la fermeture transitive npm n'est pas encore figée par un lockfile consommé. Le futur job devra enregistrer la résolution effective et les versions installées dans son reçu, ou rester BLOCK si la reproductibilité requise n'est pas satisfaite.
- Compatibilité documentaire ≠ installation réussie ≠ création du simulateur exact ≠ navigation Safari ≠ recette iPhone physique.

## Garde d'exécution conservée

Si et seulement si le renderer exact et la fixture synthétique sont remis par une voie normale déjà admise, le futur smoke reste :
- manuel uniquement, sans trigger push/pull_request/cron ;
- runner GitHub-hosted macOS standard, 15 minutes maximum ;
- permissions minimales `contents:read` ;
- aucun secret, endpoint de production, accès projet ou donnée réelle ;
- un seul worker, fixture locale, aucun `--relaxed-security` ;
- aucune répétition automatique ; toute incompatibilité ou dépassement du plafond termine BLOCK.

Le budget/Actions reste régi par OWNER #7736203076 : absence de moyen de paiement déclarée, usage bloqué à épuisement du quota inclus ; quota résiduel à vérifier au lancement. Cette clarification ne vaut ni autorisation de dispatch ni admission du runner.

## Décision

`PASS_SCOPE_DRIVER_COMPATIBILITY_DOCUMENTATION_ONLY` : paire candidate fixée pour iOS 26.2, Xcode 26.3, Node 22.23.2.

`UNKNOWN` : disponibilité runtime du type iPhone 14 Pro Max, image réellement fournie au dispatch, résolution transitive, installation Appium, démarrage WDA, session Safari et comportement du renderer.

`BLOCK_APPROVED_RENDERER_FIXTURE_HANDOFF` et `BLOCK_MOBILE_ENVIRONMENT_ADMISSION` restent inchangés. Le premier prérequis matériel reste le handoff autorisé du renderer exact et de la fixture. Aucun workflow ni driver n'a été activé ou exécuté.
