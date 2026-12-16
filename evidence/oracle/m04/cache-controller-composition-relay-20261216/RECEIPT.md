# M04 — cache documentaire et contrôleur, composition DEV isolée
**Verdict : PASS_SCOPE_M04_CACHE_CONTROLLER_COMPOSITION_46_OF_46 / NO_CHANGE_REQUIRED_TO_EXISTING_CACHE_CANDIDATE / PARK_NATIVE_BINDER_AND_COMBINED_PACKAGE / NO_PROMOTION.**

## Sujet et critères
Main épinglé ac0f098d81e931ec647296857dd318aac7a87965, ETAT b90ba54543e43a473ffb9950f8fc3514ed8bbd03. Reçu précédent m04/maintained-reader-suite-20261216-relay1335@bcb9800a3595717b84a0cf306da5766543fab3ed (14/14) consommé sans rejouer la suite. Candidat cache aa9efd3e03d226e6ff78ee88270ecd0d8b41492b, candidat contrôleur strict 04d7a8be4997b21ea7089a701b9daa876bc66405. Le test compare la composition effective sans cache documentaire et avec le flag déjà présent dans le candidat cache, sur les mêmes sept sources ASCII synthétiques, oracle indépendant découpé en blocs de 16384 octets, plafond fixture 128 GET. Il vérifie également le latch de dérive et STOP après un hit cache.

Huit sources récupérées en base64 via GitHub et rehashées avant import, script exact et terminal ci-dessous. Pour reproduire, construire pins.json comme liste d'objets {ref,path,sha,base64} à partir de ces pins :
| Ref | Path | Blob |
|---|---|---|
| ac0f098d81e931ec647296857dd318aac7a87965 | jarvis/__init__.py | 0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51 |
| idem | jarvis/core.py | c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601 |
| idem | jarvis/model.py | 7bb5dae15b35432b3efdf552f57cdeb5cb0722b4 |
| idem | jarvis/memory.py | 74fe8113f3512d58450d3342d33ed8cdaebd8d56 |
| idem | jarvis/hermes_document.py | e77afaed5b0722eb708af82a577d1851cda19d8b |
| aa9efd3e03d226e6ff78ee88270ecd0d8b41492b | jarvis/github_document.py | 2f217d42895268b0c5db85541fe0c1342349d387 |
| idem | tests/test_m04_github_reader.py | 2ef949d8ada1b226f8c357cbaad5feada4faac18 |
| 04d7a8be4997b21ea7089a701b9daa876bc66405 | jarvis/m04_controller.py | 066ddd668232ce908fad63fd4a716c544bed9034 |

## Exécution et challenge
Mac macOS 12.7.6 x86_64, CPython 3.13.7, scratch privé neuf /tmp/jarvis-m04-cache-controller-relay-o99PnD. Commande réellement exécutée : env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=<scratch>/home TMPDIR=<scratch>/tmp LANG=C GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0 /usr/local/bin/python3 -I -S -B witness.py. PID 4993, exit 0 observé, runtime wrapper 7.33 s. Git fixture local, hooks désactivés, protocol.allow=never ; aucun credential réel. Modules complets importés, seul GhReadOnlyGet remplacé par BudgetGet fixture ; objets locaux provenant de Git fixture, GET mémorisés dans le double pour éviter répétition des subprocess Git, chaque appel au double compté. Pas de processus gh, de réseau applicatif ni de binder.
- RED : contrôleur strict sans le flag cache documents : 31/46 pages, 128 appels, 129e refusé. Pas de couverture complète annoncée.
- GREEN : réutilisation exacte du flag existant cache_verified_documents=True. Le blob local après le changement en scratch est **b0c5134c6f6ba021173e894953e874b3056a29ab**, identique au contrôleur de aa9efd3e déjà lu via GitHub ; aucune nouvelle modification produit à publier. 46/46 pages conformes (octets, offsets, index, SHA1 blob, SHA256 source) ; 113 GET = 92 ref + 7 commits + 7 blobs + 7 trees, 15 appels de marge, aucun refus budget.
- Challenge cache chaud : second contrôle HEAD contradictoire refuse CANONICAL_HEAD_DRIFT ; le latch reste révoqué lorsque HEAD nominal revient, sans GET supplémentaire. STOP à chaud refuse sans GET supplémentaire ; ancien callback échappé après sortie refuse également. Le fixture Git reste propre.
- Il s'agit du budget synthétique sur tailles du candidat aa9efd3e, pas d'une mesure HTTP, Oracle ou du corpus main actuel. Les critères de qualification et les protections ne sont pas modifiés.

## Preuves primaires
- [witness.py](witness.py) blob 729c62f45ae500b3252077e41eac7e4972d66589, SHA256 2791be85b62a23ba623a274ef95d152faa7aabc632441fbb0933921929f0739f, 6295 octets.
- [terminal.log](terminal.log) blob 9c7094ef0f3bde279dab465aebc9264a0e55628e, SHA256 54005f5af00fc79e7cb8a576c40191f0cf4a62b5f87d281b125d8b2033aab4b9, 901 octets. Les deux blobs distants correspondent exactement aux hashes des fichiers locaux exécuté/produit. Exit 0 du wrapper observé séparément.

## Limites et suite
Aucune qualification de la classe transport réelle, du binder natif, du cycle M03, du package complet, ni revue indépendante. Le contrôleur a été testé avec document_result de main et le lecteur candidat ; pas de claim/bail M03. La correction existe déjà dans la branche cache : REUSE, pas de nouveau patch produit. Activité ancien chat UNKNOWN ; aucun effet sur le lot partagé. Aucun main/ETAT, PR, rebase, merge, Oracle, Quant, projet réel, permission, credential, service, coût, STOP ou activation modifié. C2 STOP/NON_EXECUTED ; T03 NON_EXECUTED ; T04 BLOCK_REAL_M04_ADMISSION ; N4/N5 BLOCK ; BLOCK_M04_SOURCE_READER_COMPATIBILITY non levé. Suite utile : projection wire via binder sur fixture et réconciliation du binder candidat, puis package maintenu sur checkout exact ; revue distincte et M03 callsite séparés.
