# R07 — M03 Supervisor.claim_document_scope → M04 GhReadOnlyGet → Hermes registry → M06

**Decision:** `PASS_M03_SUPERVISOR_M04_GH_READONLY_GET_HERMES_M06`

**Type:** evidence-only DEV composition. No product source changed, no PR, merge, rebase, activation or promotion.

**Evidence branch:** `support/r07-supervisor-live-gh-cas-composition-20261216`.

## Déduplication et nouveauté du lot

Le contrôle M06 du 16 décembre a déjà consommé le lot antérieur M03 `Store.claim()` direct → M04 contrôleur → registre natif/CAS. Cette tranche précédente n'est pas comptée comme une nouvelle qualification ici.

Le présent lot est distinct : il appelle le nouveau point d'entrée candidat `Supervisor.claim_document_scope()` depuis la branche M03, puis transmet son callback à M04. Il exerce aussi la classe candidate réelle `GhReadOnlyGet` via un exécutable `gh` synthétique local, au lieu de remplacer la classe par un double Python. Aucun résultat de l'ancien lot n'est rejoué ni requalifié.

## Sujets exacts

- Base main au moment du test : `480c7e7220920af33bbbbdb8556c2a4cda3770e9` (ETAT blob `f6fb9d20a38ae7acbf329556b4270449113d774b`). Les fichiers sources main ont été épinglés à `e747b168e375970b2ff10c4e395107b1122ea8f5`; les commits main intermédiaires observés ne modifiaient que ETAT.
- M03 Supervisor : `m03/lease-backed-supervisor-bridge-dev-20261216` @ `5265c8c3e520ba7b9d5639aeebe05503b97afee4`, `jarvis/supervisor.py` blob `1abc6f00e0433c47b7ce999c20a2a374989b14cb`.
- M04 contrôleur : `m04/controller-owned-registry-scope-20261216` @ `21f71a58bce9416c61afd181b92023476bfe75c3`, `jarvis/m04_controller.py` blob `be9c32b853a01f267f4903a2d2ca3217d53083fa`.
- M04 lecteur/guard : `m04/gh-config-parent-guard-dev-20261216` @ `cb09c563e5e7d2044af1042d69a5ea07ff0b44b9`, `jarvis/github_document.py` blob `b0af82fd88e9c737f3ecbb53300bdbfd6a35e1be`.
- M06 binder : `m06/f29-owned-entry-cas-fix-20261216` @ `2101663bb80de57fbfdabaffd86a992ddd7ced3f`, `jarvis/hermes_document.py` blob `c23e7d688a330862a7617a2e52765e6b1a83c19a`.
- Hermes `tools/registry.py` et `tools/arg_validation.py` : `NousResearch/hermes-agent` @ `750c82d8c6ea29fe0d431cd71d4baef86692eb64`.
- Les 15 blobs sources sont vérifiés dans le witness et détaillés avec SHA-256 et taille dans `source-pins.json`.

## Exécution

- Hôte : MacBook-Air.lan ; Python 3.13.7 / Darwin.
- Commande : `python3 -I -B -S supervisor_live_gh_composition.py`.
- Processus : `96884` ; exit code : `0`.
- Deux dépôts GitMemory locaux synthétiques ont été créés, avec deux tâches Store : `r07other` avait une priorité supérieure à `r07livegh`. `Supervisor.claim_document_scope(grant, ...)` a revendiqué `r07livegh`, conformément au projet du DocumentGrant, sans prendre la tâche de l'autre projet.
- Le callback issu de Supervisor a été consommé par le contrôleur M04. Le chemin de lecture a utilisé le vrai `GhReadOnlyGet` candidat et le vrai `GitHubDocumentReader`; seul le binaire `gh` était un script shell synthétique qui renvoyait des JSON locaux. Cinq invocations Popen, cinq endpoints GitHub simulés. Aucun vrai binaire gh, réseau, token ou credential.
- Le registre Hermes natif, le binder M06 et le vérificateur M06 ont été chargés depuis les blobs épinglés. Le reçu documentaire indique `claim_status=UNKNOWN`, `authority_granted=false`, `controller_coverage=COMPLETE_VERIFIED`, `model_coverage=EXCERPTS_ONLY`.

## Résultats

- `Supervisor.claim_document_scope()` → lease projet-scopé → callback actif : PASS.
- Exclusion du projet non autorisé pourtant plus prioritaire : PASS.
- Callback Supervisor consommé par M04 et lecture documentaire via `GhReadOnlyGet` : PASS.
- HOME et GH_CONFIG_DIR privés en mode 0700 : PASS.
- Parent non fiable world-writable : refus `GH_PRIVATE_HOME_REQUIRED` avant Popen.
- GH_CONFIG_DIR non vide : refus `GH_CONFIG_NOT_EMPTY` avant Popen.
- Arguments inconnus et requêtes `find_many` dupliquées : refus avant Popen.
- STOP projet M03 : callback révoqué ; la reprise du projet ne réactive pas l'ancien lease ; M04 refuse et aucun Popen supplémentaire n'est lancé.
- Handler échappé après fermeture du contrôleur : refus.

## Limites

Ce test n'appelle pas `Supervisor.cycle()`, le backend modèle, l'approbation d'une proposition ni le cycle complet de tâche. Les deux GitMemory sont des dépôts locaux synthétiques ; le DocumentGrant est construit par le harnais, sa provenance n'est donc pas authentifiée. L'origine de requête et `objective_version` ne sont pas liés.

Non testés : vrai binaire gh, réseau GitHub, token/credentials, import complet JARVIS/Hermes, suites maintenues, projet réel, Oracle/Quant, runtime, iPhone, endurance, activation ou promotion. Le statut de claim M06 reste UNKNOWN et aucune autorité n'est accordée.

La branche M03 reste candidate divergente ; aucun rebase, merge ou intégration n'a été tenté. Les branches M04/M06 restent candidates. Aucun fichier produit ni ETAT n'a été modifié. C2 et tous les STOP restent inchangés.

## Prochaine action

M03 doit compléter l'origine/version et la preuve d'admission du DocumentGrant, puis faire qualifier le cycle Supervisor complet. M04 conserve la responsabilité du contrôleur et du lecteur ; M06 reste reviewer indépendant. R07 attend ces preuves avant toute qualification E2E ou promotion.

## Artifact hashes (SHA-256)

- `witness.py`: `a4651d53ab1ddbd37d86847b2c4a0e77263b8c8f88d169319232ef1e5ad4fd48`
- `source-pins.json`: `ff4b0a847d5baa8000dbb05766d939a3c4220e371d4d7f05d873cfb206c827e0`
- `run.json`: `3727769551f3d450838eac8421914a0dd9be5f98f0b98dbd82f2a13bb754c2f9`
- `terminal.log`: `be8fd4bfa63f448ee7b1ec196adb48b6d2f75a4cb2949c253d4fe0041f760bc5`