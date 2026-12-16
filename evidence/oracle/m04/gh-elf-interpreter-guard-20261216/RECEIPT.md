# M04 DEV — fermeture du finding ELF PT_INTERP avant remise de GH_TOKEN

Date : 16 décembre 2026.

**Verdict :** `PASS_SCOPE_M04_ELF_PT_INTERP_GUARD_FRAGMENT` / `PARK_FULL_CHECKOUT_AND_INTEGRATION` / `NO_REAL_ADMISSION`.

## Identités et provenance

- Branche isolée : `m04/gh-elf-interpreter-guard-20261216`.
- Base initiale : main `e2acb05d859018b7d13011e02512bfc4b322e01f`. Code commit : `c659ded1a97975a6272604e1dbe36d6c3ff3b98a`. La branche a ensuite été réconciliée avec main `a9d71a42c846b93c33b80e738a2a57f4713177af`, `31d3da5d331b82974577eac2c0a62cb2cb923977` et `715342880a4d19e0a11e8ceb84bdecfac326f963` ; les déplacements vérifiés entre ces HEAD ne concernaient que `ETAT.md`. Depuis `715342880a4d19e0a11e8ceb84bdecfac326f963`, main a avancé à `fc4ca7b3fb365b98d95381884d4e81cf87bbe258` par un seul commit `ETAT.md`-only M02. Le blob main de `jarvis/github_document.py` est resté `13b895e77c469aac565068a063cf4ee0d8c9cd27`. La branche reste isolée ; aucune fusion sur main.
- PR93 préexistante laissée intacte : OPEN/DRAFT, HEAD `6f42db654c533fe81f876b175b77271d8364305e`, base `90fedf852c8f2b9677f9e91a3e204f635601d000`. Aucune mise à jour, rebase, fusion ou modification de PR93.
- Sujet PR93 réutilisé : `jarvis/github_document.py` blob `d264b858568b4c0dbaf33493d14448618c43ab6b`, test précédent `7ff2570c07cb5ba64891ffac9360be40d9b47f8d`.
- Finding primaire réutilisé sans rejeu : challenge M04 [commentaire #7753894785](https://github.com/fahimahmedb/JARVIS/pull/93#issuecomment-7753894785), reçu evidence-only au commit `94e60c86196443ff710236637fc4c19057885b7b`, reçu blob `45e3750e1fe4147a00de45f4def74e26a166186a`. Il démontre le binaire root-owned dont le `PT_INTERP` pointait vers un chargeur UID 65534 dans /tmp sticky ; le garde PR93 l'acceptait et le chargeur recevait le seul témoin `SYNTHETIC-ONLY-M04-ELF-INTERPRETER`. Aucun vrai secret n'a été utilisé.
- Source candidate corrigée : `jarvis/github_document.py` blob `67b75c5cd77867cfd0b0bc1a3324ad97282f85ed`.
- Régression maintenue ajoutée : `tests/test_m04_executable_integrity.py` blob `8fe78b250f035b24178bb20cf659e80a1920edc4`.
- Témoin exécuté et archivé : `fragment-witness.py` blob `d225adc478eabfc1d4ec9c50903f3b7c16a0fdc8`, SHA-256 `fe4b7c40a70c1525ab05bac251db2632b34f548d74851e17e739a1a54f6b7014`.
- Terminal archivé : blob `cad76ebbdfb2fd3521487bf1ec8617dae708d660`, SHA-256 `0c831848b3738687a48e77093106018cdf9627452fe4866a1d8f7e6749f7611b`.

## Correction minimale candidate

Le résolveur refuse les formats non Linux/ELF et lit les en-têtes par `pread` borné, sans charger le binaire complet. Il valide les tailles et bornes ELF, limite le nombre de program headers à 4096 et le segment `PT_INTERP` à 4096 octets, exige un chemin absolu correctement terminé et au plus un segment `PT_INTERP`. Il résout récursivement chaque interpréteur avec les mêmes contrôles de propriétaire, modes, répertoires et symlinks, limite la profondeur à 4 et détecte les cycles par identité `(st_dev, st_ino)`. L'ouverture utilise `O_NOFOLLOW` et compare l'identité inode avant analyse. Un ELF statique sans `PT_INTERP` reste admissible.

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
- Une première invocation du témoin a échoué avant les cas par `NameError` (import `tempfile` manquant dans le harness). Correction limitée au harness, aucun octet produit changé ; seconde invocation : 7/7 PASS. Les deux états sont consignés dans le terminal.

## Limites, décisions et frontière

- La suite maintenue complète, le checkout/package complet et les régressions transport ne sont pas exécutés. Le témoin exécuté est un fragment isolé, pas une qualification du module complet.
- Le test effectif est ELF64 little-endian sur x86_64 ; les chemins ELF32 et big-endian sont implémentés mais NON TESTÉS. Aucun runtime Oracle ARM64 n'a été utilisé.
- Pas de contrôle de `binfmt_misc`, de provenance/hash/version du binaire `gh`, de dépendances dynamiques/RPATH, de portée effective du token, ni de l'identité runtime read-only. Le correctif ne vaut pas preuve de chaîne d'approvisionnement complète.
- Aucun vrai `GH_TOKEN`, exécutable `gh`, réseau, dépôt/projet réel, Hermes runtime, Oracle, Quant, permission, quota, STOP, coût, activation ou admission n'a été utilisé ou modifié.
- Aucun avis reviewer distinct revendiqué ; aucune PR créée ; aucune fusion/promotion. Le code reste un candidat DEV isolé.
- `BLOCK_M04_SOURCE_READER_COMPATIBILITY` demeure ; T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`. Aucun gate n'est levé.
- Ancien fil M04 : activité physique `UNKNOWN`. Cette branche distincte n'établit pas sa cessation.

**Prochaine action admissible :** exécuter la suite maintenue et les tests transport dans un checkout complet et un environnement Linux cible autorisé, puis obtenir une revue distincte avant toute intégration. Ne pas utiliser ce témoin comme admission réelle.
