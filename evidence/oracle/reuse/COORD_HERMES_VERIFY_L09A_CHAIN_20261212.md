# COORDINATEUR — second contrôle Hermes et chaîne L09A vérifiés — 2026-12-12

Base main cf6c74ddbbb9bdda121ca0ca0df61f2892ead3d4 ; ETAT b591318d757c5fc7800ec8e7828e63fc6a1c3ecc ; MANDAT 37469364e8facdc24522be4dfac351eefff8d8df ; ROADMAP de18c86fd82be2656f432fe4256a8d1d84836682 ; rôle coordinateur 977a967820a1a934edeb212453a0373a813e32fa. Reçu précédent 3f322d46ab16bb23e34a2a2a6c8c4c928988b2f2, blob 2ceab2fb5ae8cbfec7d97ca7be3dc65d9369bc66. OWNER demande uniquement présentation de la revue technique exacte du second contrôle, sans resoumettre start_process, sans changer blocages, compte, source, droits, services ou installation. Périmètre coordinateur : présentation de la revue, lecture de résultat, consolidation L09A et GitHub, aucune intégration.

## Lot 1 — présentation exacte du second contrôle (pas celui de création)

Historique Desktop Commander appareil Oracle 8ceea4d9-4c05-4e47-8030-07f293642676, entrée start_process 12/12/2026 19:50:52 UTC (20:50:52 Paris) retrouvée, initialement refusée : Error: Command not allowed: "sudo" is in the blockedCommands setting. Avant présentation, une seule entrée correspondait aux trois marqueurs VERIFY_EXIT, ORIGINAL_HOME_SOURCE_DENIED, PASS_SCOPE_DEDICATED_SOURCE_VERIFIED. Arguments originaux (deviceId de l'appareil source ajouté au ciblage, le journal local ne le stocke pas dans arguments) :
```json
{
  "command": "set -Eeuo pipefail; trap 'r=$?; printf \"VERIFY_EXIT=%s\\n\" \"$r\"' EXIT; test \"$(hostname)\" = quant-p0-targer; test \"$(getent passwd jarvis-qual | cut -d: -f7)\" = /usr/sbin/nologin; STATUS=$(sudo -n /usr/bin/passwd -S jarvis-qual); printf '%s\\n' \"$STATUS\"; test \"$(printf '%s\\n' \"$STATUS\" | awk '{print $2}')\" = L; sudo -n -u jarvis-qual -- /usr/bin/env -i HOME=/var/lib/jarvis-qual PATH=/usr/bin:/bin GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_OPTIONAL_LOCKS=0 /bin/bash -eu -c 'id; test \"$(id -u)\" = 994; test \"$(id -g)\" = 987; test \"$(id -G)\" = 987; test ! -x /home/ubuntu; test ! -r /home/ubuntu/jarvis-reuse.pj6wmLVd/hermes-source/pm/lock.json; echo ORIGINAL_HOME_SOURCE_DENIED; cd \"$HOME/hermes-source\"; stat -c \"%a %U %G %n\" . .git; test \"$(stat -c \"%a:%U:%G\" .)\" = 700:jarvis-qual:jarvis-qual; test \"$(git rev-parse HEAD)\" = 750c82d8c6ea29fe0d431cd71d4baef86692eb64; git rev-parse HEAD; test \"$(git hash-object pm/lock.json)\" = aebdcea15058750a7eb82f92b0c16e479fe474ac; test \"$(git hash-object uv.lock)\" = 274f123cf618acc6ca87aaa55376dfb6f7abda34; echo LOCKS_EXACT; test -z \"$(git -c core.fsmonitor=false status --porcelain --untracked-files=all)\"; test -z \"$(git remote)\"; test ! -e .git/objects/info/alternates; test ! -L .git/objects/info/alternates; FOREIGN=$(find . \\( ! -user jarvis-qual -o ! -group jarvis-qual \\) -print -quit); test -z \"$FOREIGN\"; echo CLEAN_NO_REMOTE_NO_ALTERNATES_OWNERSHIP_PASS; python3 --version; if command -v python3.14; then :; else echo PYTHON314_NOT_ON_PATH; fi; if command -v uv; then :; else echo UV_NOT_ON_PATH; fi; echo PASS_SCOPE_DEDICATED_SOURCE_VERIFIED'; systemctl show quant-local-model.service quant-research-worker-v2.timer -p Id -p ActiveState -p MainPID -p ActiveEnterTimestamp; echo PASS_POST_BOOTSTRAP_CHECK",
  "timeout_ms": 3000,
  "deviceId": "8ceea4d9-4c05-4e47-8030-07f293642676"
}
```
review_device_call uniquement, avec tool_name start_process, arguments ci-dessus et client_error exact, retour awaiting_user, UI intégrée effectivement affichée. Aucun appel start_process soumis par le coordinateur dans cette session. Ancienne création PID 788991/call_id 3758dc77-a2e9-4a00-8768-240496c1902b non rejouée. Le panneau présentait la demande, pas une exécution automatique.

## Lot 2 — résultat réel de la confirmation OWNER

OWNER signale avoir cliqué le panneau de cette conversation et fournit call_id 46891baf-ba8c-416f-beb4-666710eb2944. get_tool_result sur cet identifiant, pas de rejeu. Retour exact utile :
```text
Process started with PID 789809 (shell: /bin/bash)
Initial output:
jarvis-qual L 2026-12-12 -1 -1 -1 -1
/etc/bash.bashrc: line 7: PS1: unbound variable
uid=994(jarvis-qual) gid=987(jarvis-qual) groups=987(jarvis-qual)
ORIGINAL_HOME_SOURCE_DENIED
700 jarvis-qual jarvis-qual .
700 jarvis-qual jarvis-qual .git
750c82d8c6ea29fe0d431cd71d4baef86692eb64
LOCKS_EXACT
CLEAN_NO_REMOTE_NO_ALTERNATES_OWNERSHIP_PASS
Python 3.12.3
PYTHON314_NOT_ON_PATH
UV_NOT_ON_PATH
PASS_SCOPE_DEDICATED_SOURCE_VERIFIED
MainPID=786136
Id=quant-local-model.service
ActiveState=active
ActiveEnterTimestamp=Sat 2026-12-12 15:40:31 UTC

Id=quant-research-worker-v2.timer
ActiveState=active
ActiveEnterTimestamp=Sat 2026-12-12 15:40:31 UTC
PASS_POST_BOOTSTRAP_CHECK
VERIFY_EXIT=0

Process 789809 has finished execution
```
PASS_SCOPE_DEDICATED_SOURCE_VERIFIED et PASS_POST_BOOTSTRAP_CHECK. BLOCK_TECHNICAL_CONFIRMATION_BOOTSTRAP_VERIFY levé. Préparation isolée compte/source vérifiée dans son périmètre : compte verrouillé L, UID/GID 994/987 et groupe unique, refus HOME/source origine, dossier source et .git 0700, HEAD 750c82d8c6ea29fe0d431cd71d4baef86692eb64, pm/lock.json aebdcea15058750a7eb82f92b0c16e479fe474ac, uv.lock 274f123cf618acc6ca87aaa55376dfb6f7abda34 (tests de la commande), arbre propre, absence remote/alternates, ownership intégral. Quant deux états actifs, même PID et timestamps que les contrôles antérieurs, pas une preuve de continuité absolue. Pas de modification de Quant. Aucun nouveau droit, installation, téléchargement ou mise en service par ce contrôle.

Réserve : /etc/bash.bashrc PS1 unbound variable, non fatal dans cette exécution attestée ; ne pas modifier la configuration système, retenir qu'env -i n'exclut pas les effets des fichiers d'initialisation shell. Pour future qualification, environnement shell contrôlé à spécifier dans l'admission. Python 3.12.3, Python 3.14 et uv absents du PATH dédié ; pas preuve d'absence exhaustive hors PATH. BLOCK_TOOLCHAIN_PINNED_NOT_DEMONSTRATED maintenu : pins 3.14.9+20261021 et uv 0.13.5 ; archive uv 0.13.15 historique non substituée. Ancien témoin PASS_HERMES_ISOLATED_SOURCE_BOOTSTRAP / --help offline non exécuté dans cette commande ; BLOCK_BOOTSTRAP_NOT_DEMONSTRATED pour le témoin complet historique seulement, non pour la préparation compte/source désormais prouvée. Aucun import, exécution de Hermes, modèle, preuve egress/metadata ou isolation OS complète. Autorisation OWNER actuelle ne couvre ni acquisition supplémentaire, ni installation, ni activation, ni extension de la recette ; admission distincte nécessaire. Pas de rejeu du contrôle réussi.

## Lot 3 — nouvelles livraisons L09A, contrôle coordinateur sans réexécution des tests

Builder : commit 92f40649436ac30a47e62509405e39ad27376bdd, dossier evidence/lot-09/builder-temporal-delivery. CHAIN_RECEIPT.md blob 54cbe0d660e9319deeec65fe86a90381d9f58160, CHAIN.json 90a2f425264533576da35291edb13b6f2c3709b5, CHAIN.log fb54b171927dbfca2fd1298856771ad393e6cf8a, CHAIN_SHA256SUMS 31e825a2fbc54ab92c96c3501ee8cb5e89ee7a17. Relecture de l'ensemble, logs Builder PID5995/6063/6165, contrôle indépendant de la livraison (coordinateur, pas nouveau reviewer de rendu). Six fichiers du manifeste SHA256 et SHA1 blobs Git recalculés, 6/6 PASS. Quatre payloads de commits natifs décodés et SHA1 objets Git recalculés, 4/4 PASS, liens parent/tree conformes. Self-tests SHA1 et SHA256 abc PASS. Archive temporelle originale du commit 244a107473b45817f4acd8ad99bd74f251cdf38c, blob 9b72aa4d82005bdfe3de818d1f0fb9a918bd28e3, conservée ; décompression CRC/ISIZE et patch extrait en mémoire.

Vérification effective supplémentaire de la chaîne, sans exécuter code ni écrire dans un checkout : arborescence GitHub non tronquée du canon historique ffb62169b107e905630a0ea03611a0afe802cc24, reconstruction des objets tree récursifs à partir des modes/noms/blobs, vérification du blob de base du dashboard. Application stricte en mémoire des hunks (contextes complets, positions, nombres de lignes, anciens et nouveaux hash préfixes, pas de fuzz), vérification Git SHA1 de chaque patch et des arbres complets à chaque étape. Contre-exemple déjà démontré par Builder : temporal.patch seul refuse la racine (exit 1). Résultat primaire coordinateur :
```text
PASS_SCOPE_L09A_EXACT_CHAIN_COORDINATOR
stage 0 tree 73f7566c1f06638b40a4b564bab1f0c5f2b27429
stage 1 patch 3401829c2f8db13a58306b7aa1e137efa27538f0 tree 2f7c83c16e120ba9f010c784d0fd7ad74058b13d dashboard 2649a2c86d2b0e381200d794032526deb7ad24b0
stage 2 patch 41d9f9c1cb7d495d65c288f9ee7880dfd5e0f845 tree b874eeb134c34c50edee5de213576291802de285 dashboard 2bc087f83117c2e56970d00d5440525f283cc7b5
stage 3 patch 7af02cfb15d9896bba18562537f6996167c92586 tree 995c84c2250509a71f13bc9358f552ab0e250163 dashboard f98d86959471532eaa6b1e2e0c7d3be8b6b719ce
```
Toutes les étapes concordantes avec CHAIN.json ; commit final 2b84d604312959ab8481454d265dbf687d3fb74b. Ce sont des identités vérifiées en mémoire, non une intégration dans le dépôt. Diff complet des deux arbres GitHub non tronqués entre base historique et main cf6c74ddbbb9bdda121ca0ca0df61f2892ead3d4 : seuls ETAT.md et quatre fichiers preuves coordinateur diffèrent, aucun chemin jarvis/, tests/, docs/lot-09/ ni manifest Python ne diffère. Aucune modification de code canonique, ni CI, ni test runtime. BLOCK_L09A_EXACT_INTEGRATION_CHAIN levé pour récupération et vérification de la chaîne ; intégration dans main non admise, recontrôle de HEAD nécessaire lors d'une future intégration. Le verdict de la chaîne ne transforme pas les tests précédents en preuve HTTP/iPhone.

Reviewer distinct : commit dea4196d352de6694c2004d2c5347f16fb289a8f, evidence/lot-09/reviewer-temporal-20261212/RECEIPT.md blob 13935265e07ec7ccb33c136a974de4df14177de1. Reçu primaire durable lu, PASS_SCOPE_TEMPORAL_RENDER pour f98d86959471532eaa6b1e2e0c7d3be8b6b719ce, candidat déclaré 2b84d604312959ab8481454d265dbf687d3fb74b. Le reviewer précise que son journal historique brut n'a pas été récupéré, mais a exécuté trois groupes de contre-épreuves de récupération distinctes sur fonctions AST isolées, blob exact, fixtures, Python 3.13.5 x86_64 : T01 stabilité HTML du même read_at malgré délai et nouvelle lecture simulée ; T02 signal après lecture UNKNOWN ; T03 recul/absent/bool UNKNOWN. Sorties brutes incluses au reçu, script SHA256 88a1c07b829dc0a406c899264ec9d9b102747357e259ee44f7db426fed7e57de, journal 3d77136c7fdedcf651a6606347bd25b72c0f79a6c2c5b675d4be4c79e83a40f4 selon reçu. Le script/log séparés n'ont pas été recalculés ici ; pas d'auto-revue, pas de duplication ni nouvelle exécution des tests. La réserve temporelle est levée sur le rendu pur exact ; BLOCK_TEST_NETWORK_ISOLATION, HTTP du candidat, iPhone, intégration et promotion restent non qualifiés/non admis. Aucun cumul des 3 groupes avec les résultats Builder. L09A prochain geste : admission distincte d'intégration isolée et recette de non-régression pertinente puis HTTP distinct ; ne pas appliquer à main avant admission. L09B distinct.

## Décision de reprise
M01 Qwen P0 intact. M02 avance : préparation compte/source vérifiée, confirmation technique levée ; ancien témoin CLI complet et environnement natif restent à traiter selon admission. M02 réel, M03, promotions BLOCK. P0 OWNER : admission distincte du prochain lot Hermes, limitée à inventaire/qualification des pins et préparation native/isolement, avec téléchargement ou installation explicitement admis séparément si nécessaire ; aucune substitution silencieuse ni dépense. P0 L09A : chaîne et reçu exacts reçus et vérifiés, attendre admission d'intégration/recette, pas de duplication des rôles. STOP sur frontière réelle du mandat ; pas de travail asynchrone, aucune autre mutation Oracle ou Quant. Facturation Oracle UNKNOWN.
