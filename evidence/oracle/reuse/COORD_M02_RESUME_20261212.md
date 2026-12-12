# COORDINATEUR — réconciliation M02 / admission native — 2026-12-12

Base main ffb62169b107e905630a0ea03611a0afe802cc24 ; ETAT ae83401fec70f63ccd3c1b4f50dbc6e8ea91f2c9 ; MANDAT 37469364e8facdc24522be4dfac351eefff8d8df ; ROADMAP de18c86fd82be2656f432fe4256a8d1d84836682 ; rôle coordinateur 977a967820a1a934edeb212453a0373a813e32fa. Permissions GitHub observées pull/push/admin, main non protégée dans la liste des branches ; ce n'est pas une garantie de protection serveur. Périmètre unique : reçu de coordination et ETAT. Aucun changement de mandat, code candidat, Oracle, droits, dépenses, données/projets réels ou promotion.

## Lot 1 — témoin bootstrap, lecture seule et challenge

Appareil Oracle 8ceea4d9-4c05-4e47-8030-07f293642676 ; appels terminés PID 788359 et 788394, shell /bin/bash. Contrôles getent, stat, journalctl, systemctl show et find borné aux dossiers jarvis-* / hermes-* du HOME ubuntu (noms de fichiers seulement). Sorties utiles observées :

```text
quant-p0-targer
aarch64
ubuntu
ACCOUNT_RC=2
ABSENT /var/lib/jarvis-qual
directory ubuntu ubuntu /home/ubuntu/jarvis-reuse.pj6wmLVd/hermes-source
active
active
-- No entries --
JOURNAL_RC=0
END_READ_ONLY
```

```text
JARVIS_BOOTSTRAP_PATHS
jarvis-gate-stage.IG6SpF6r
jarvis-qwen-gate.ydTiI2Dx
jarvis-qwen-repair.nUfRSDt5
jarvis-reuse-transfer.mbzsGSFL
jarvis-reuse.pj6wmLVd
jarvis-stage.1OGijxHW
jarvis-stage.Xoc7PRW7
jarvis-stage.tMoZzXpq
JARVIS_BOOTSTRAP_LOG_NAMES
/home/ubuntu/jarvis-qwen-gate.ydTiI2Dx/stage.log
/home/ubuntu/jarvis-qwen-repair.nUfRSDt5/stage.log
UNIT_PROPERTIES
Result=success
ExecMainStatus=0
LoadState=not-found
ActiveState=inactive
QUANT_SNAPSHOT
MainPID=786136
Id=quant-local-model.service
ActiveState=active
ActiveEnterTimestamp=Sat 2026-12-12 15:40:31 UTC

Id=quant-research-worker-v2.timer
ActiveState=active
ActiveEnterTimestamp=Sat 2026-12-12 15:40:31 UTC
END_READ_ONLY
```

Contre-exemple concret : Result=success et ExecMainStatus=0 sur unité not-found/inactive ne sont pas un reçu d'exécution. Aucun journal accessible, compte et destination absents ; recherche de noms limitée (pas exploration de secrets ni preuve exhaustive d'absence historique). Recherche des pièces conversation/library pour le marqueur : dossier de référence et anciens transcripts Qwen retrouvés, pas de sortie bootstrap finale dans les extraits. Mac hors ligne lors de la liste des appareils ; pas d'accès au terminal historique. Verdict BLOCK_BOOTSTRAP_NOT_DEMONSTRATED inchangé ; premier prérequis suivant absent = identité dédiée. Étape historique UNKNOWN. Quant modèle et timer actifs au contrôle, pas preuve de santé ou de continuité absolue. Aucun sudo, replay, écriture Oracle ou requête modèle.

## Lot 2 — réconciliation des reçus existants, sans reproduire leurs tests

HEAD de review/m02-traceability-20261212 = 82c3d6151d2e9ed27da6bff165bddd5cf40b3262 ; reçu M02_ARCHIVE_RECOVERY_REVIEW_20261212.md blob bfba7f98aa7c85a09ea90d5be2a10e3e0daeba2f lu au SHA exact. Le reviewer a vérifié ZIP 42566 octets SHA256 7571a852cb84775908a3362a8ceb4ce0aa11493432fad2cc5c06dd3ee099af9e, 21/21 entrées, 53 résultats archivés, 13 cas synthétiques, 15 requêtes déclarées, 0 requête runtime observée. Le ZIP n'est pas présent dans cette session : aucune prétention de recalcul indépendant ici. PASS_SCOPE_ARCHIVE_INTEGRITY et PASS_SCOPE_ARCHIVED_LOG_AND_TRACE_RECONCILIATION ; BLOCK_ORIGINAL_QA_ARCHIVE_NOT_RECOVERED levé, origine historique globale UNKNOWN limitée, BLOCK_REAL_M02 inchangé. Pas de nouveau test. Prochaine recette native C2/proof seulement après admission, capture indépendante avec fixture/run_id détachés et vrai callback Hermes ; pas de promotion sur ce seul cas.

HEAD coord/hermes-pr-compat-20261212 = eafdbd1e240412d11aaa8c398919b83d169e128f ; HERMES_PR_COMPATIBILITY_20261212.md blob eed3304684a40154c59380bef5a8934fcce86674 lu. PASS_SCOPE_PR_COMPAT_SYNTHETIC selon reçu coordinateur précédent ; ne pas le présenter comme revue indépendante. Deux tests PR natifs sans assignee deviennent incompatibles avec garde fail-closed ; conserver refus explicite, variante assignée qui exerce réellement collecte, race et preuves, sans convertir contrat PR en local-only ni autoriser login ambiant. Arbitrage OWNER encore dû selon reçu. Même-home/routed, login effectif, writers homogènes, SQLite natif et suite complète non qualifiés. Référence Builder 237cb03c510ee33847c6260817452dc48b95ed72 ; QA indépendante a83dd2a1e46877463faa367519fec6bc36e1806c, DELETE borné acquis. Aucune intégration de patchs.

Inventaire branches GitHub : main ffb62169b107e905630a0ea03611a0afe802cc24 ; builder/hermes-guards-20261212 237cb03c510ee33847c6260817452dc48b95ed72 ; qa/f03-reassignment-20261212 a83dd2a1e46877463faa367519fec6bc36e1806c ; qa/hermes-resume-20261212 eab56e7c9a10d6342f6f0d9a2566fdacacfd3443 ; park/l09b-local-control 557215285db6a63d44e09d8c08ece16baf4cb2d9 ; park/m03-gptoss-cutover 17c4878b8f12b02d7d9e55777a046e93bef0b749 ; deux branches de reçus ci-dessus. L09A candidat isolé et archive exacte réservés Builder/reviewer selon OWNER, aucun nouveau reçu identifié dans cet inventaire, pas de qualification supposée ni tâche dupliquée. L09B distinct. Qwen P0 reçu 5854d362bf607ea868c661609a564bab38633327 relu, pas de rejeu.

## Lot 3 — écart matériel du toolchain et stratégie de prochaine admission

Appel Oracle PID 788438 terminé : stat + SHA256 de l'archive déjà acquise, python3 --version, command -v python3.14, inventaire premier niveau JARVIS, hash-object sans -w du verrou, lecture JSON via Python -B sans exécution du code Hermes.

```text
ACQUIRED_UV
16705348 /home/ubuntu/jarvis-reuse.pj6wmLVd/uv-arm64.tar.gz
9c7ffc5ef480251577f6388ef1c09b5d717a61df5b23bdbd03ebf63ee9102767  /home/ubuntu/jarvis-reuse.pj6wmLVd/uv-arm64.tar.gz
HOST_INTERPRETER
Python 3.12.3
PYTHON314_NOT_ON_PATH
ACQUISITION_TOP_LEVEL
acquire.log
hermes-source
models
qwen-tool-gate-v1.claim
qwen-tool-gate-v1r.claim
uv-arm64.tar.gz
PINNED_LOCK
aebdcea15058750a7eb82f92b0c16e479fe474ac
{'python': '3.14.9+20261021', 'uv': '0.13.5'}
END_READ_ONLY
```

Acquisition archive uv 0.13.15 confirmée conforme au script oracle_acquire.sh blob 3b0f9537678c5a90bc8adf933841c01e9dedd61c ; elle n'est pas l'outil de recette PM épinglé. Release source 750c82d8c6ea29fe0d431cd71d4baef86692eb64, pm/lock.json blob aebdcea15058750a7eb82f92b0c16e479fe474ac lu depuis GitHub et hashé sur Oracle. Artefacts ARM64 GNU exacts déclarés par le verrou (pas téléchargés) :
- uv 0.13.5 : https://github.com/astral-sh/uv/releases/download/0.13.5/uv-aarch64-unknown-linux-gnu.tar.gz ; SHA256 4bb69cf95ed13f23713bb7bc09f241896ea0c75b7c557e615a20604b82f9c403.
- CPython 3.14.9+20261021 : https://github.com/astral-sh/python-build-standalone/releases/download/20261021/cpython-3.14.9+20261021-aarch64-unknown-linux-gnu-install_only.tar.gz ; SHA256 847895ba727440b012207bb0192282d7e182eb991ae5c7bb5c35c6a12a99e732.

pm/_uv.py blob 4d78c69e021137733c51af0babf1ece6167a441d : _toolchain utilise _installed_location via verrou, non découverte du PATH ; absence du binaire verrouillé = erreur (ou None en probe lecture seule). pm/AGENTS.md 2981aaccbc8c52622cee4914ebea1f123e3b93e3 prescrit PM, pas mutation brute pip/uv. pm/testenv.py 5ad503ea7168b5811dcf7bb7cf2f12ebb8478006 offre un environnement de tests séparé (groupes dev/test, extras all par défaut) ; pm/cli.py 1804700b1f5578a909c91cc907a2137014a07eed L250–345/1073 montre que --test-environment s'ajoute à la fermeture par défaut et que la synchronisation normale choisit all, sans compatibilité avec --tools-only. Contre-exemple : avoir Python 3.12 sur PATH et uv 0.13.15 correct au digest d'acquisition ne démontre ni présence du toolchain PM verrouillé ni testenv minimal ; demander --test-environment sans délimiter le périmètre peut élargir les dépendances. Aucun import/exécution PM effectué. Présence d'autres caches hors zone observée UNKNOWN, compatibilité 0.13.15 non testée, pas de déclaration d'incompatibilité intrinsèque.

Décision de coordination : REUSE acquisition intacte, ne pas refaire source/poids/Qwen ; BLOCK_TOOLCHAIN_PINNED_NOT_DEMONSTRATED dans l'environnement dédié, déjà absent. Après autorisation OWNER du seul bootstrap manquant, inventorier sous identité dédiée les outils/cache exacts ; si absents, admission distincte des seuls artefacts épinglés et de la fermeture réellement nécessaire, avec plafond de ressources/stockage/egress et vérification hashes avant usage. Utiliser le testenv natif séparé avec extras justifiés après contrôle des dépendances ; pas d'installation globale all/browser/skills, pas de lock régénéré, ni pip système. Avant tout import/test : HOME dédié, refus filesystem/metadata/réseau externe au niveau OS, loopback fixture seulement, aucun secret ; test réel des canaris requis. Recette PR native selon reçu eafdbd1, puis C2/proof selon 82c3d6 lorsque le chemin de modèle isolé est admis. Tests prévus, aucun lancé dans ce lot. Les deux contrôles documentaires précédents sont clos ; ne pas refaire.

## Reprise
Seule prochaine action matérielle : obtenir le transcript bootstrap historique (y compris premier échec/code de sortie ou PASS authentifié et chemin/identité), ou admission OWNER explicite d'une reprise limitée au premier artefact manquant. Arbitrage refus PR sans assignee selon reçu de compatibilité. Après garde et bootstrap, admission toolchain/egress séparée. L09A continue dans son périmètre réservé, pas d'empiètement. STOP limite d'autorité / absence de tâche indépendante admissible ; aucune activité asynchrone. Toutes observations Oracle sont lecture seule ; coût additionnel engagé par ces actions : aucun achat ni appel facturable volontaire, facture Oracle UNKNOWN.
