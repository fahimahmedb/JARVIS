# M04 DEV — fermeture du finding ELF PT_INTERP avant remise de GH_TOKEN

Date : 16 décembre 2026.

**Verdict :** `PASS_SCOPE_M04_ELF_PT_INTERP_GUARD_FRAGMENT` / `PARK_FULL_CHECKOUT_AND_INTEGRATION` / `NO_REAL_ADMISSION`.

## Identités et provenance

- Branche isolée : `m04/gh-elf-interpreter-guard-20261216`.
- Code/test candidats actuels : `jarvis/github_document.py` blob `4c4e7fde47f6029841236c73cace84360a1e5df0` ; `tests/test_m04_executable_integrity.py` blob `9728490c4214f85fab2d6510e12675b7d601c1fa`.
- Base initiale : main `e2acb05d859018b7d13011e02512bfc4b322e01f`. Code commit initial `c659ded1a97975a6272604e1dbe36d6c3ff3b98a`. La branche a été réconciliée jusqu'à main `715342880a4d19e0a11e8ceb84bdecfac326f963`. Main a depuis avancé jusqu'à `74dd4df951aa37bf465f88aa1c61d8dc70976922` par des changements AGENTS, rôles, skills, capacités, documentation, preuves et ETAT ; aucun ne modifie `jarvis/github_document.py`. Son blob main reste `13b895e77c469aac565068a063cf4ee0d8c9cd27`. Les contrats actuels `MANDAT.md`, `AGENTS.md`, `roles/README.md` et `skills/README.md` ont été relus ; M04 est actuellement nommé « premier projet utile » et les incréments M04/M05 restent applicables. La branche reste un candidat DEV séparé, sans rebase sur ces changements documentaires.
- PR93 préexistante laissée intacte : OPEN/DRAFT, HEAD `6f42db654c533fe81f876b175b77271d8364305e`, base `90fedf852c8f2b9677f9e91a3e204f635601d000`. Aucune mise à jour, rebase, fusion ou modification de PR93.
- Sujet PR93 réutilisé : `jarvis/github_document.py` blob `d264b858568b4c0dbaf33493d14448618c43ab6b`, test précédent `7ff2570c07cb5ba64891ffac9360be40d9b47f8d`.
- Finding primaire réutilisé sans rejeu : challenge M04 [commentaire #7753894785](https://github.com/fahimahmedb/JARVIS/pull/93#issuecomment-7753894785), reçu evidence-only au commit `94e60c86196443ff710236637fc4c19057885b7b`, reçu blob `45e3750e1fe4147a00de45f4def74e26a166186a`. Il démontre le binaire root-owned dont le `PT_INTERP` pointait vers un chargeur UID 65534 dans /tmp sticky ; le garde PR93 l'acceptait et le chargeur recevait le seul témoin `SYNTHETIC-ONLY-M04-ELF-INTERPRETER`. Aucun vrai secret n'a été utilisé.
- Témoin final exécuté et archivé : `fragment-witness.py` blob `0300106cc1934310668edf4dca34493b056b4172`, SHA-256 `3558834b754b37d1d8d0e44a059d105cb1d483bf8e3a009aa588c663caaee567`.
- Terminal final archivé : blob `767977e6487489001b6d9e75b1ce4a79e19b5a5d`, SHA-256 `e53e5315855b2a071f55d82d203dc7013526d3cd1002700ae9b24236fd3a481b`.

## Correction minimale candidate

Le résolveur est limité à Linux ELF64 little-endian et refuse les autres formats. Il lit les en-têtes par `pread` borné, sans charger le binaire complet. Il valide les tailles et bornes ELF, limite le nombre de program headers à 4096 et le segment `PT_INTERP` à 4096 octets, exige un chemin absolu correctement terminé et au plus un segment `PT_INTERP`. Il résout récursivement chaque interpréteur avec les mêmes contrôles de propriétaire, modes, répertoires et symlinks, limite la profondeur à 4 et détecte les cycles par identité `(st_dev, st_ino)`. L'ouverture utilise `O_NOFOLLOW` et compare l'identité inode avant analyse. Un ELF statique sans `PT_INTERP` reste admissible.

Le test maintenu ajouté construit un ELF principal de confiance dont le `PT_INTERP` désigne un fichier exécutable étranger sous /tmp sticky et vérifie le refus avant `Popen`. La classe de tests est explicitement limitée à Linux ; le cas avec `chown` exige root et peut être SKIP hors de cet environnement.

## Vérification réellement exécutée

- Témoin function-level sur CPython 3.13.5, Linux x86_64, UID 0, /tmp sticky, `cc` disponible : 7/7 PASS.
  - ELF dynamique normal accepté ;
  - symlink de confiance canonisé ;
  - `PT_INTERP` étranger refusé ;
  - cycle d'interpréteur refusé ;
  - ELF statique sans `PT_INTERP` accepté ;
  - ELF tronqué refusé ;
  - shebang refusé.
- Le binaire à `PT_INTERP` étranger n'a pas été exécuté dans notre témoin ; seule la garde a été testée. Le transfert réel du sentinel avait déjà été démontré dans le challenge réutilisé.
- `py_compile` exécuté sur la nouvelle méthode de test : PASS.
- Une première invocation du témoin v1 a échoué avant les cas par `NameError` (import `tempfile` manquant dans le harness). Correction limitée au harness, aucun octet produit changé ; v1 puis le témoin final v2 : 7/7 PASS. Les deux états sont consignés dans le terminal.

## Limites, décisions et frontière

- La suite maintenue complète, le checkout/package complet et les régressions transport ne sont pas exécutés. Le témoin exécuté est un fragment isolé, pas une qualification du module complet.
- Le test effectif est ELF64 little-endian sur x86_64 ; aucun runtime Oracle ARM64 n'a été utilisé.
- Pas de contrôle de `binfmt_misc`, de provenance/hash/version du binaire `gh`, de dépendances dynamiques/RPATH, de portée effective du token, ni de l'identité runtime read-only. Le correctif ne vaut pas preuve de chaîne d'approvisionnement complète.
- Aucun vrai `GH_TOKEN`, exécutable `gh`, réseau, dépôt/projet réel, Hermes runtime, Oracle, Quant, permission, quota, STOP, coût, activation ou admission n'a été utilisé ou modifié.
- Aucun avis reviewer distinct revendiqué ; aucune PR créée ; aucune fusion/promotion vers main. Le code reste un candidat DEV isolé.
- `BLOCK_M04_SOURCE_READER_COMPATIBILITY` demeure ; T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`. Aucun gate n'est levé.
- Ancien fil M04 : activité physique `UNKNOWN`. Cette branche distincte n'établit pas sa cessation.

**Prochaine action admissible :** exécuter la suite maintenue et les tests transport dans un checkout complet et un environnement Linux cible autorisé, puis obtenir une revue distincte avant toute intégration. Ne pas utiliser ce témoin comme admission réelle.
