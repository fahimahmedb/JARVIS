# M05 — Safari iOS smoke, candidat de workflow INERTE

Claim #7735500560. Décisions OWNER #7734567730 / #7734605653. Matrice réutilisée #7734705502, base b27a58bfd0f405811dd802321102aa6fba009fb5. Ne pas installer ni déclencher. Ce fichier est documentaire, hors .github/workflows. Le job est explicitement désactivé et les raccords renderer+fixture et installation/lock Appium restent fail-closed. Les versions directes Appium 4.1.0 / XCUITest 13.10.1 sont désormais un candidat documentaire, pas une installation qualifiée. Il n'est **pas prêt au dispatch** et n'est pas une nouvelle voie de construction.

## 1. Entrées exactes / lot réellement visé

Premier smoke: iPhone 14 Pro Max, Safari dans un simulateur iOS Apple sur runner macOS standard, un seul job 15 minutes. Un simulateur n'est pas un appareil physique. Priorité au modèle exact; en son absence, BLOCK pour ce modèle, aucune substitution silencieuse. Un profil de classe différent exige un verdict distinct.

* PR27 HEAD 8c308fb9a99702019d884c518232641af0e45fe1; BUILD_RECEIPT blob 24f7a4f7ab1d9b7bb551c2a6a812178150ce6a9d, GATEWAY_RECEIPT a87583515a9e22ff43f628547d99c276382c2fb6. Le renderer historique PR27 a 1218 fichiers / 52781712 B, outputHash 727cba5667206e332580cd6a7cd64ac64467e78db19ae27a195b077915b4c2ba, reçu SHA256 cd33f667e5e1ed91a2a584f8fc1a4e654c733a1193862ac6d12f0c4011f69fd4, manifeste SHA256 df91b8dbe253ae29e8aa754a05398cbe577c5df2173c7e52ebe7a96a6bc9d243, seal SHA256 350b81ff152b066ad6368c033f7a7d5c72b1fe7e04416674dce32dd1dd17c236.
* Le bundle consultation intégré ultérieur est **différent** : reçu 275ea559738f7a3190f924ebb825d77f9c71e43c @6f37e9db6645440a63c7f3a77138bcab205ec543, 1225 fichiers / 52797839 B, outputHash 7c0eca779497916ed7a0aa099cb8a8349abbfdf1c6abdd218b40671ade56dcc9. Ne pas mélanger. Le smoke PR27 historique ne prouverait pas la consultation intégrée ultérieure ni les huit tests actuels. Pour le parcours consultation, une entrée exacte et séparément admise reste nécessaire.
* GET des arbres main, PR27, native cd93b92726967176acaf8b21e164db1eb5bcfa2e et support matrice non tronqués: aucun chemin dist-webapp ou archive renderer correspondante, aucun workflow. GET Actions artifacts total_count=0; releases=[]; PR27 runs pull_request et push = []. Les archives de preuves ne sont pas les bundles. Présence physique actuelle et transfert autorisé de l'artefact restent UNKNOWN; pas de récupération sur Oracle ou du staging refusé.
* Réemployer le contrôle natif de provenance et d'intégrité existant, tools/m05_renderer_preflight.mjs blob 8982697f6d9467e5d2e062cb3d78125f9d8dd500, outputIntact exact, reçu et manifeste ancrés ci-dessus, absence de liens et modification entre vérification/usage. Le contrôle ARM historique ne démontre pas à lui seul ces propriétés sur un runner macOS.
* Une fixture locale explicitement admise, strictement synthétique, sans secret, sans endpoint réel ni gateway de production, et le verrou de dépendances applicable doivent être fournis par leur voie normale. Le launcher ARM historique dépend de Linux; ne pas le transposer en contournant ses protections. Aucun npm ci, installation, reconstruction, transfert ou ouverture exécuté. Aucun mécanisme alternatif d'accès à un artefact inventé.

## 2. Candidat workflow (JSON, sous-ensemble YAML 1.2)

```json
{
  "name": "M05 — Safari iOS smoke (INERT CANDIDATE)",
  "on": {
    "workflow_dispatch": {}
  },
  "permissions": {
    "contents": "read"
  },
  "jobs": {
    "safari_smoke": {
      "if": "${{ false }}",
      "runs-on": "macos-15",
      "timeout-minutes": 15,
      "steps": [
        {
          "name": "Unresolved approved renderer and fixture handoff — do not run",
          "shell": "bash",
          "run": "echo 'BLOCK_M05_APPROVED_RENDERER_FIXTURE_HANDOFF'\nexit 1"
        },
        {
          "name": "Inventory installed Apple simulator support",
          "shell": "bash",
          "run": "set -euo pipefail\nxcodebuild -version\nxcrun simctl list runtimes available\nxcrun simctl list devices available\nxcrun simctl list devicetypes\nxcrun simctl list -j > \"$RUNNER_TEMP/m05-simulator-inventory.json\""
        },
        {
          "name": "Unresolved approved Safari DOM driver and fixture receipt",
          "shell": "bash",
          "run": "echo 'BLOCK_M05_EXACT_SAFARI_DRIVER_AND_FIXTURE'\nexit 1"
        }
      ]
    }
  }
}
```

Le blocage est intentionnel: il manque le handoff admis du renderer exact et de la fixture compatible macOS, ainsi que l'installation, la fermeture transitive et le reçu du driver. Le choix direct Appium 4.1.0 + XCUITest 13.10.1 est documenté mais non exécuté. Les étapes non résolues doivent être remplacées par le raccord **déjà admis et revu** correspondant au sujet, pas par un contournement. Ne pas enlever le job désactivé sur la base de cette note. Aucun workflow ne peut être dispatché depuis ce fichier; GitHub exige la présence de la définition workflow_dispatch sur la branche par défaut, qui n'est pas modifiée ici. Aucun lien Run workflow effectif à fournir actuellement.

## 3. Séquence du premier smoke, après admission effective uniquement

1. Vérifier juste avant dispatch: budget qui arrête les dépassements applicable à Actions, quota résiduel, permissions effectives du runner et Actions, artifact/fixture disponibles, identités exactes, rollback, revue distincte. Un job maximum, aucune relance automatique, macos-15 standard seulement. Les droits GitHub repo pull/push/admin observés ne démontrent pas les droits Actions.
2. Inventaire Xcode/runtime/device types réels du job. Le snapshot macos-15 documente Xcode 26.3 installé mais 16.4 par défaut : sélectionner explicitement 26.3 si le chemin existe, puis vérifier xcode-select -p, xcodebuild -version et node --version. iOS 26.2 est le runtime candidat. Exiger le type iPhone 14 Pro Max exact dans simctl devicetypes; sinon BLOCK, sans substitution. Ne pas télécharger un runtime manquant dans ce lot. Enregistrer version image, macOS, Xcode, runtime et moteur. Créer un unique appareil éphémère au modèle choisi; boot et bootstatus selon commandes simctl documentées; conserver UDID, vérifier l'état effectivement démarré. Nettoyage du seul UDID créé, sur succès/échec; ne pas nettoyer d'autres appareils.
3. Démarrer exclusivement la fixture synthétique préadmise avec les contrôles existants, origine http://127.0.0.1:<port-local> et aucun endpoint de production. Vérifier liaison privée, disponibilité et intégrité des entrées/ressources. L'accès loopback depuis Safari simulé doit être constaté, pas déduit du curl hôte. simctl openurl du seul UDID vers l'origine locale, puis capture simctl io; un code 0 de openurl ou une capture seule n'est pas une preuve de navigation ou DOM correct. Si origine non joignable, noter BLOCK sans exposition externe.
4. Appium 4.1.0 + XCUITest 13.10.1 sont le candidat direct pour Node 22.23.2 / Xcode 26.3 / iOS 26.2. Vérifier au runner la compatibilité effective, le lock/closure transitive et appium driver list avant session. Ne pas utiliser ce couple pour iOS 18.5 (latest not tested). Session sur UDID choisi, browserName=safari, automationName=xcuitest, route locale identifiée. Vérifier le DOM réellement reçu, les éléments et actions applicables du sujet exact, taille viewport/visualViewport, orientation et captures synthétiques selon matrice existante; aucun faux PASS si le navigateur n'a pas atteint la fixture. Ne pas créer de nouveau témoin ou route. En absence de driver compatible, la simple ouverture/capture ne dépasse pas OBSERVATION_ONLY; pas de qualification UI.
5. Conserver receipt et version exacts, codes de sortie distincts, résultat/limite par phase, nettoyage fixture/appareil. Aucun téléchargement massif d'artefacts; journaux et captures minimaux, retention courte uniquement après admission. Pas de token personnel, clé OWNER, log d'environnement ou secret. Une capture ne suffit pas à prouver le tactile physique, le clavier réel, le réseau iPhone, la révocation ou STOP. Séparer la suite React/Vitest (huit titres exacts blob 37cd1147e32cc6a4ff8b5544460fb1bf3a2b7bf2, fixture 979100eaf07db4b9183ea510e83e01c0e26cbf1e, gate 41778bfca9af2c467028b92474080b5a47823b9b) du test Safari. Aucun huit-test nouveau compté ici, aucun montage/rebuild des sources non admises.

## 4. Budget et état

OWNER #7734605653 rapporte une capture historique à 13h15 Paris: 12 USD inclus, 0 utilisé à cet instant. OWNER #7736203076 clarifie qu'aucun moyen de paiement n'est enregistré et que l'usage est bloqué à l'épuisement du quota inclus; le prérequis de non-dépassement est satisfait sur déclaration OWNER, sous réserve que le compte reste inchangé. Actions enabled=true, allowed_actions=all, default permissions=read; aucun workflow enregistré. Le quota résiduel n'est pas relu via API et doit être vérifié au lancement. Au tarif documenté de 0.062 USD/min, 15 minutes représentent 0.93 USD de compute théorique, pas une charge engagée ni un plafond garanti. Aucun dispatch. Le premier BLOCK matériel reste le handoff renderer+fixture admis; admission runner/device et reçu d'installation restent dus.

Sources publiques consultées: https://developer.apple.com/documentation/safari-developer-tools/installing-xcode-and-simulators ; https://github.com/actions/runner-images/blob/main/images/macos/macos-15-Readme.md ; https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax ; https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow ; https://docs.github.com/en/billing/reference/actions-runner-pricing ; https://appium.github.io/appium-xcuitest-driver/latest/guides/capability-sets/ ; runner image figée au commit https://github.com/actions/runner-images/blob/106c7fdcaabe811e1d729457a761ca9ffe17d01e/images/macos/macos-15-Readme.md ; Appium package https://github.com/appium/appium/blob/appium%404.1.0/packages/appium/package.json ; driver package https://github.com/appium/appium-xcuitest-driver/blob/v13.10.1/package.json ; compatibilité https://github.com/appium/appium-xcuitest-driver/blob/v13.10.1/docs/getting-started/system-requirements.md ; capabilities https://github.com/appium/appium-xcuitest-driver/blob/v13.10.1/docs/reference/capabilities.md. Inventaire publié n'est pas le runtime du prochain runner.

## 5. Contrôles effectués dans V8 (source-only)

JSON.parse du bloc généré et 10 assertions structurelles exécutées sur cet objet, toutes réussies:
- manual_only: PASS
- single_job: PASS
- standard_macos: PASS
- timeout_15: PASS
- explicit_disabled: PASS
- contents_read_only: PASS
- first_step_blocks: PASS
- driver_block: PASS
- no_actions_or_secrets: PASS
- no_boot_or_download: PASS
Aucun parseur GitHub Actions, runner, simulateur, navigateur, DOM, huit tests natifs, fixture, build, Tailscale, Oracle ou Mac OWNER exécuté. Aucune nouvelle activation/automation, droits, merge, main/ETAT, ni coût engagé. Refus #7698321540, BLOCK_LOCAL_BROWSER_POLICY et essais 01/02 consommés maintenus. Verdict READY_CANDIDATE_INERT_ONLY / BLOCK_MOBILE_ENVIRONMENT_ADMISSION / BLOCK_APPROVED_RENDERER_FIXTURE_HANDOFF. C01/C10 PARTIAL, F21/F22 PARK. Ne pas confondre ce document avec une livraison opérationnelle iPhone.