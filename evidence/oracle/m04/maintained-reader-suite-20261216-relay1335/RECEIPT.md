# M04 — régression maintenue du lecteur cache documentaire (relais 13:35 CET, 16 décembre 2026)

**Verdict : PASS_SCOPE_M04_CACHE_CANDIDATE_MAINTAINED_GITHUB_READER_TESTS_14_OF_14 / NO_CHANGE_REQUIRED_READER_ON_THIS_SUITE / PARK_COMBINED_PACKAGE_AND_NATIVE_TRANSPORT / NO_PROMOTION.**

## Sujet et provenance
- Main lu avant le lot : `ac0f098d81e931ec647296857dd318aac7a87965`, ETAT blob `b90ba54543e43a473ffb9950f8fc3514ed8bbd03`.
- Candidat exact : `m04/document-page-cache-budget-refresh-20261216@aa9efd3e03d226e6ff78ee88270ecd0d8b41492b`. Il ne s'agit pas d'une fusion avec main ou le candidat contrôleur.
- Reçu antérieur `m04/utf8-pagination-budget-boundary-20261216-relay@9cae4c11a81ebe182992d799b1380c1e0cdd8a89` réutilisé : témoin source-slice 5/5 ; la suite maintenue restait à exécuter. Ne pas attribuer ce résultat antérieur au présent test.
- Six fichiers récupérés via le connecteur GitHub en base64, décodés dans un scratch privé neuf sur Mac et contrôlés byte-for-byte par formule Git SHA-1 (6/6). Pins et procédure dans [materialize.py](materialize.py).
- Blobs : `__init__.py 0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51`, `core.py c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`, `model.py 7bb5dae15b35432b3efdf552f57cdeb5cb0722b4`, `memory.py 74fe8113f3512d58450d3342d33ed8cdaebd8d56`, `github_document.py 2f217d42895268b0c5db85541fe0c1342349d387`, `test_m04_github_reader.py 2ef949d8ada1b226f8c357cbaad5feada4faac18`.
- Mac macOS 12.7.6 x86_64, CPython 3.13.7, Apple Git 2.37.1. Environnement de test vidé par env -i, HOME et TMPDIR privés, aucun GH_TOKEN/GITHUB_TOKEN/OPENAI_API_KEY ; Git fixture local, protocol.allow=never, hooks désactivés. Aucun checkout complet ni réseau applicatif.

## Exécution réelle
`python3 -I -S -B materialize.py` puis `env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=<scratch>/home TMPDIR=<scratch>/tmp LANG=C GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0 python3 -I -S -B run_reader.py > terminal.log 2>&1`.
Le runner importe les modules entiers exacts et exécute uniquement la classe maintenue GitHubReaderTests, pas GhGetTests. Sortie 14 tests, 0 échec, 0 erreur, 0 skip, 17.525 s ; processus PID 3184 terminé exit 0 (19.02 s de runtime du wrapper).
Les assertions incluent membership exact, pagination, erreurs de blob/taille/arbre, dérive HEAD, cache désactivé par défaut, LRU borné, clé blob, cache concurrent, et parcours synthétique de sept sources : 46 pages/113 GET, 686105 octets cache (plafond 128 GET). Ces trois chiffres sont les assertions du test exact ; ils ne sont pas la mesure actuelle du corpus GitHub ni des requêtes HTTP réelles.
Contre-exemples maintenus : mauvais grant/commit, même blob autre chemin, symlink, invalidation sur drift, arbre forgé/tronqué/dupliqué. Aucun ajout ou affaiblissement de critère.

## Artefacts primaires
- [materialize.py](materialize.py) blob `d2a14f376db2bf2fa63fb28a7882d5a6deec8683`, SHA-256 `efe24b46cd4fbb886046376b829d65a1f5fbcabf4183981fa8d5e7d9ba11da25`.
- [run_reader.py](run_reader.py) blob `4c6d8c377e3a1ab265d25408d2fa8a49fdfab3fa`, SHA-256 `9fb51b672c92e463da5e1e8f0b330fe2794f26083544322ed377dd2330cd4556`.
- [terminal.log](terminal.log) blob `001d151ec1b23df0d5092c572741dc57e31a3c0a`, SHA-256 `92ec95a11f2cdd773a4a6c4d66f7ce58a69f15206dbba5907095692bb1361e00`.
- Les trois blobs distants correspondent aux octets locaux relus. Terminal de l'interpréteur conservé ; exit 0 du wrapper observé via le retour du processus.

## Décision et limites
Suite GitHubReaderTests entière PASS sur ces six modules épinglés, au lieu d'un témoin de fragments. Aucun changement de code requis par cette suite. Aucune revendication concernant GhReadOnlyGet réel, suite JARVIS complète, binder Hermes natif, modèle, performance Oracle, sécurité de production, admission ou revue indépendante. Le budget 46 pages/113 GET est le fixture exact de aa9efd3e, pas un rafraîchissement du corpus actuel. Le témoin UTF-8 séparé couvre déjà le snapshot plus récent ; pas de rejeu.
Activité physique ancien chat UNKNOWN. Scratch distinct, aucun effet partagé hors nouveaux fichiers de preuve sur branche réservée. Aucun rebase, merge, PR, main/ETAT, Oracle, Quant, projet réel, droit, STOP, credential, service, coût additionnel, installation ou activation modifié. C2 STOP/NON_EXECUTED ; T03 NON_EXECUTED ; T04 BLOCK_REAL_M04_ADMISSION ; BLOCK_M04_SOURCE_READER_COMPATIBILITY et N4/N5 BLOCK inchangés.
Prochaine action M04 : réconcilier la lecture/cache avec les tests consommateurs du contrôleur sur modules exacts et fixture locale, sans appeler le transport réel, puis obtenir la revue distincte. Le câblage du cycle M03 reste hors périmètre M04.
