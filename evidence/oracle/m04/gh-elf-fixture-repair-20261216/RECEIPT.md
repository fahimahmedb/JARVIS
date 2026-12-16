# M04 DEV — réparation de la fixture shebang

Date : 16 décembre 2026.

**Verdict :** `PASS_SCOPE_SHEBANG_FIXTURE_LITERAL_SEMANTICS` / `PARK_MAINTAINED_TESTS_PENDING_EXACT_CHECKOUT` / `KEEP_BLOCK_M04_ELF_DEPENDENCY_CLOSURE` / `NO_PROMOTION`.

## Identités exactes

- Base candidate : branche `m04/gh-elf-interpreter-guard-20261216` @ `689c27f893aaf23ccb89f950914f4cc6edf76825`.
- Branche isolée de correction : `m04/gh-elf-fixture-repair-20261216`.
- Commit de correction du test : `7dc1e0fba0d0f342c8e44403c756ffe551baf4aa`.
- Fichier modifié uniquement : `tests/test_m04_executable_integrity.py`.
- Blob avant : `9728490c4214f85fab2d6510e12675b7d601c1fa`.
- Blob après : `396c25a41ce687daba012253d5ae861b9f362714`.
- Terminal : `evidence/oracle/m04/gh-elf-fixture-repair-20261216/terminal.log`, blob `07541a22a2dbbb6d1bc2c0e2ae6031767722d472`.

## Correction minimale

- Renommage de `test_foreign_owned_shebang_interpreter_refused_before_spawn` en `test_shebang_script_refused_before_spawn`.
- Correction des deux chaînes pour écrire de vrais LF, au lieu de deux caractères littéraux `\\n`.
- Le test affirme désormais seulement que le wrapper script est refusé avant spawn par le garde ELF. Il ne prétend pas vérifier l'ownership de l'interpréteur shebang : le garde refuse le script comme format non-ELF. Le test séparé `test_foreign_owned_elf_interpreter_refused_before_spawn` reste distinct.

## Vérification réellement exécutée

- CPython 3.13.5 / Linux 6.18.64 x86_64.
- AST et littéraux exacts du source corrigé : `PASS_EXACT_SOURCE_LITERAL_AST`; le contenu interpréteur contient 2 LF, 0 séquence backslash-n littérale ; le suffixe du shebang contient un LF.
- Fixture temporaire : `PASS_FIXTURE_VALID_LF`; 17 octets, 2 LF, 0 séquence backslash-n littérale.
- Sorties exactes dans le terminal épinglé ci-dessus.

## Limites conservées

- Le test unittest maintenu, la suite M04 complète, le checkout/package et les régressions transport ne sont pas exécutés : le runtime local ne contient pas de checkout JARVIS.
- La branche candidate ELF demeure fortement divergente du main courant ; aucun rebase, merge ou PR.
- La correction ne ferme pas la dépendance ELF dynamique : `DT_NEEDED`, `DT_FILTER`, `DT_AUXILIARY`, `RPATH/RUNPATH`, cache du chargeur, provenance du binaire, `binfmt_misc`, architecture cible, portée réelle du token et identité read-only restent non qualifiés.
- Aucun vrai `GH_TOKEN`, exécutable `gh`, Popen, réseau GitHub, projet réel, Hermes runtime, Oracle, Quant, permission, service, coût, STOP ou activation utilisé/modifié.
- C2 reste `STOP/NON_EXECUTED`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, N4/N5 `BLOCK`.

**Prochaine action :** sur checkout Linux exact autorisé, exécuter le test maintenu et la régression M04 complète ; traiter séparément la fermeture de dépendances ELF avant tout handoff de credential. Aucun handoff ni accès réel n'est admis par ce reçu.
