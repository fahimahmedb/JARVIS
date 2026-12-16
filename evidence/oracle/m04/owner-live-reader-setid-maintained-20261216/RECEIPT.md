# M04 — tests maintenus OWNER LIVE / lecteur / setuid-setgid

Date : 16 décembre 2026

**Verdict :** `PASS_SCOPE_M04_OWNER_LIVE_READER_SETID_MAINTAINED_TESTS_30_OF_30` / `PARK_FULL_PACKAGE_AND_LINUX_LOADER_CLOSURE` / `KEEP_BLOCK_M04_SOURCE_READER_COMPATIBILITY_AND_T04`.

## Sujet exact et identité des sources

- Candidat testé : branche `m04/owner-live-reader-setid-composition-20261216`, HEAD `cf2f0a14d0b74330562f0c6890f3576a6838a0d7`.
- Réconciliation lue contre le main courant `a4b6477765ea68a582e26a22e2b3890a1314e4f9` : 8 commits ahead / 31 behind, merge-base `8ffb830f906ddb19cf59442064e5e647ea2cf1fb`. Aucun rebase, merge ou promotion.
- Source candidate `jarvis/owner_document.py` : blob `ce58cb45c8bbefe46ec715e31c877071110b5c6f`.
- Tests exacts :
  - `tests/test_m04_owner_document.py` : `f0da4a00dc0d6b0f33fad823c1f09ed6fa07e55d`.
  - `tests/test_m04_live_owner.py` : `af91024a7d34d1575c4e4c9061585596451689e7`.
  - `tests/test_m04_owner_executable_privilege_bits.py` : `c0d0aca8cf5bf8c9433748ef1d96be942524eac1`.
  - `tests/test_m04_github_reader.py` : `a9bc739cba5fba73f6582f46c9c63b0e000487d9`.
- Dépendances épinglées, identiques byte-for-byte entre le candidat et main :
  - `jarvis/__init__.py` : `0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51`.
  - `jarvis/core.py` : `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.
  - `jarvis/memory.py` : `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.
  - `jarvis/github_document.py` : `13b895e77c469aac565068a063cf4ee0d8c9cd27`.
  - `jarvis/model.py` : `7bb5dae15b35432b3efdf552f57cdeb5cb0722b4`.
- Les dix fichiers du scratch ont été relus par `git hash-object` sur la machine d'exécution ; les dix IDs obtenus correspondent exactement aux blobs GitHub ci-dessus.

## Exécution réellement effectuée

- Machine : `MacBook-Air.lan`, macOS 12.7.6, Darwin 21.6.0, x86_64.
- Python 3.13.7 ; Git 2.37.1.
- Scratch privé et indépendant : `/tmp/jarvis-m04-owner-live-setid-maintained-20261216`. Aucun checkout JARVIS préexistant n'a été modifié.
- Commande : `python3 -S -m unittest discover -s tests -p 'test_m04_*.py' -v`.
- Résultat : **30 tests exécutés, 30 PASS, 0 échec, 0 erreur, 0 skip ; exit 0 ; 19.508 s.**
  - lecteur et transport GitHub synthétiques : 10 tests ;
  - OWNER LIVE et PTY : 6 tests ;
  - inspection documentaire et capture locale : 9 tests ;
  - garde de privilèges du binaire OWNER : 5 tests.
- Les fixtures utilisent des dépôts Git locaux, un faux exécutable `gh` et un jeton synthétique. Aucun appel réseau, binaire GH réel, credential réel, projet externe, Oracle ou Quant n'a été utilisé.
- `terminal.log` est une transcription reconstituée des fragments de sortie capturés pour le processus PID 97721 ; le test a été exécuté une seule fois. Blob `a922f95a07dc5041137d15692586ba7ba509b497`, SHA-256 `7bbe9f4bccf2721c1d47465cc9fecfadff06d1b552318112c19dfc98cffd6b86`. Manifeste `SHA256SUMS` : blob `c08e30ea56393047921b3aa69eeaea975d863b4c`.

## Challenge et portée du résultat

Les négatifs exécutés couvrent notamment : mauvais grant, dérive de référence, lecteur LIVE fourni par un caller, absence de confirmation/TTY, refus de transport sans sortie partielle, exécutable non root, bits setuid `04755`, setgid `02755` et écriture groupe/autres `0775`. Les contrôles nominaux restent acceptés.

Ce résultat qualifie uniquement ces quatre modules maintenus, sur macOS, avec les sources exactes ci-dessus. Il ne constitue pas un checkout complet ni la suite package M04 complète. Le candidat reste divergent du main et non intégré ; aucune revue indépendante n'est revendiquée.

## Limites conservées

- Ce run n'exécute pas la candidate distincte HOME / ELF ; aucun test Linux `PT_INTERP`, `DT_NEEDED`, `RPATH/RUNPATH`, `AUDIT/DEPAUDIT`, `FILTER/AUXILIARY` n'est inclus ici.
- Le `github_document.py` utilisé est le blob main `13b895e...`, pas le candidat HOME/ELF `75e5531...`. Les deux candidats ne sont pas déclarés intégrés ni combinés.
- La fermeture du chargeur ELF et la provenance/version du vrai binaire `gh` restent non démontrées. Le transfert de credential reste interdit.
- `runtime_admitted=False` demeure. Aucun runtime Hermes, modèle, route LIVE réelle, identité read-only effective, mission réelle ou admission n'est qualifié.
- `BLOCK_M04_SOURCE_READER_COMPATIBILITY`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, C2 `STOP/NON_EXECUTED` et N4/N5 `BLOCK` restent inchangés.

## Décision et prochaine action

Conserver le candidat comme preuve DEV ciblée ; ne pas rebaser, fusionner ou promouvoir sur ce seul résultat. Prochaine action admissible : checkout Linux DEV exact, réconciliation des candidats OWNER et HOME/ELF, migration explicite des fixtures script incompatibles vers les fixtures natives prévues, puis exécution de la suite maintenue combinée et revue distincte. Aucun credential réel avant fermeture indépendante de la chaîne de chargement complète.
