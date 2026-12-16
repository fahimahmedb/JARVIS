# M04 DEV — garde de l'architecture ELF avant handoff

Date : 16 décembre 2026.

**Verdict :** `PASS_SCOPE_ELF_MACHINE_GUARD_FRAGMENT` / `PARK_MAINTAINED_TESTS_PENDING_EXACT_CHECKOUT` / `KEEP_BLOCK_DYNAMIC_LOADER_CLOSURE` / `NO_PROMOTION`.

## Finding RED et sujet exact

- Candidat antérieur : branche `m04/gh-elf-interpreter-guard-20261216` @ `689c27f893aaf23ccb89f950914f4cc6edf76825`.
- Source antérieure : `jarvis/github_document.py` blob `4c4e7fde47f6029841236c73cace84360a1e5df0`.
- Le parseur ELF validait classe, endianness, type, version, tailles et PT_INTERP, mais ne lisait pas le champ e_machine. Le garde source-slice acceptait donc un ELF64 little-endian e_machine AArch64 (183) sur l'hôte x86_64 (62), avec un PT_INTERP de contrôle. L'acceptation est prouvée uniquement dans le témoin local synthétique ; l'existence et la configuration d'un handler binfmt_misc sur la cible restent UNKNOWN.

## Correction candidate minimale

- Branche DEV isolée : `m04/gh-elf-machine-guard-20261216`.
- Base : `m04/gh-elf-fixture-repair-20261216` @ `c3bbf31ec2f3a20fbe3cd572820ab28908813fc5`.
- HEAD après corrections : `4259230803098922d7262aeb6d86cd37decfa871`.
- Source `jarvis/github_document.py` : blob `da81309ce41adb77a47cd56d13b2ccf38c41e552`.
- Test `tests/test_m04_executable_integrity.py` : blob `b57c6f87709d524222cb4468789af0af7dd1ded1`.
- Le parseur lie maintenant e_machine à os.uname().machine avec deux valeurs explicitement admises : x86_64 → 62 et aarch64 → 183. Une architecture inconnue ou un ELF d'une autre architecture est refusé. La vérification s'applique aussi récursivement au PT_INTERP, car chaque interpréteur repasse par le même garde.
- Deux tests maintenus ajoutés : refus d'un ELF d'architecture étrangère avant Popen et refus d'une architecture hôte inconnue. Le test ELF vérifie le vrai magic ELF ; son assertion a été corrigée après inspection du diff, avant reçu final.

## Vérification réellement exécutée

- CPython 3.13.5 / Linux 6.18.64 x86_64.
- RED : le fragment exact source-derived de la révision antérieure accepte le fichier synthétique e_machine=183 sur hôte x86_64.
- GREEN : le fragment source-derived corrigé accepte un ELF hôte avec interpréteur hôte, refuse un ELF principal d'architecture étrangère et refuse un interpréteur PT_INTERP d'architecture étrangère.
- Le snippet du test maintenu passe l'analyse syntaxique et confirme le magic ELF de quatre octets.
- Terminal : blob `fa016c05410abe957bc78ccde1776e4709d75f79`.
- Une première version du harness de reprise a eu une SyntaxError avant exécution ; elle n'a produit aucun effet. Le harness corrigé est celui dont les sorties RED/GREEN sont consignées.

## Limites conservées

- Les fragments exécutés sont source-derived, pas une exécution du module complet ni du unittest maintenu. La suite M04/package n'est pas exécutée.
- Aucun runtime Oracle ARM64 n'a été testé ; la branche n'établit pas l'architecture réelle de la cible ni sa configuration binfmt_misc.
- Le garde ne ferme pas la résolution des dépendances dynamiques : DT_NEEDED, DT_FILTER, DT_AUXILIARY, RPATH/RUNPATH, cache du chargeur et provenance/hash/version/signature du binaire restent UNKNOWN/BLOCK. Il ne prouve pas non plus la portée réelle du token ni l'identité runtime read-only.
- Compare main observé e910ca41122afa64c6fd3915530e737399907c2c → branche HEAD : 15 commits ahead / 195 behind, diverged, merge-base 715342880a4d19e0a11e8ceb84bdecfac326f963. Aucun rebase, PR, merge ou promotion.
- Aucun vrai gh, GH_TOKEN, Popen, réseau, projet réel, Hermes runtime, Oracle, Quant, service, permission, coût, STOP ou activation utilisé/modifié.
- C2 reste STOP/NON_EXECUTED, T03 NON_EXECUTED, T04 BLOCK_REAL_M04_ADMISSION, N4/N5 BLOCK.

**Prochaine action :** sur checkout Linux exact autorisé, exécuter les deux nouveaux tests et la suite M04 maintenue ; valider sur la cible ARM64 ; fermer ensuite la dépendance ELF dynamique et obtenir une revue distincte avant toute intégration ou handoff. Aucun credential ni accès réel n'est admis par ce reçu.

## Reconciliation after publication

- Current main observed: fb2c30f762d9b6ab4557cb6d02da0201aacf8c9c; ETAT blob 76f83ffdced626520aba715f192560ac28eb208b; main jarvis/github_document.py remains blob 13b895e77c469aac565068a063cf4ee0d8c9cd27.
- Current branch HEAD before this addendum: fd71b3a15b115cdcf0d231ca322032f2a5d15751. Compare main → branch: 17 ahead / 196 behind, diverged; merge-base 715342880a4d19e0a11e8ceb84bdecfac326f963. No rebase, PR, merge or promotion.
- The separate M04 30/30 maintained-test result recorded in ETAT used the OWNER reader/setid composition and the main github_document.py blob 13b895e77c469aac565068a063cf4ee0d8c9cd27; it did not execute this candidate ELF parser or the new ELF tests. It is not reused as evidence for this branch.
- PR93 remains OPEN/DRAFT, unmerged, HEAD 6f42db654c533fe81f876b175b77271d8364305e. No change to PR93.

## Addendum — architecture map simulation

- Additional source-fragment check executed after the initial receipt: a synthetic AArch64 main ELF and AArch64 PT_INTERP loader are accepted when os.uname().machine is mocked as aarch64; the same fixture is refused when the reported host architecture is unknown (riscv64).
- Result: PASS_AARCH64_MAPPING_AND_UNKNOWN_ARCH_FAIL_CLOSED.
- This validates the mapping logic only. It is not a real ARM64 runtime or Oracle test.
- Updated terminal blob: 4338e39d358cc614281302324f9294257e04bf88.

## Final reconciliation at receipt update

- Main HEAD observed: 3a151ae8f0a443856cd196977e95da43531126d8; ETAT blob d1dfec85abfdfdbcb85b4b66a3a20f21042f78f0; main jarvis/github_document.py blob 13b895e77c469aac565068a063cf4ee0d8c9cd27.
- Branch HEAD before this receipt-only update: 436824d40a077cb7893c077a84312cbe163bf97a. Compare main → branch: 20 ahead / 197 behind, diverged; merge-base 715342880a4d19e0a11e8ceb84bdecfac326f963.
- Candidate source blob da81309ce41adb77a47cd56d13b2ccf38c41e552 and maintained test blob b57c6f87709d524222cb4468789af0af7dd1ded1 remain unchanged. Updated terminal blob 4338e39d358cc614281302324f9294257e04bf88.
- The 30/30 OWNER LIVE / reader / setid receipt was independently re-opened: branch HEAD 95d7f227ace9d58e417dfabaad2e2805b3e07e9c, receipt blob 4f58b7df69fea47bad3fc3481ee3598a3d0b190e, terminal blob a922f95a07dc5041137d15692586ba7ba509b497, SHA256SUMS blob c08e30ea56393047921b3aa69eeaea975d863b4c. It is not evidence for this ELF candidate: its github_document.py pin is the main blob 13b895e77c469aac565068a063cf4ee0d8c9cd27, on macOS, without Linux loader tests.
- No ETAT.md update made for this machine-guard lot; consolidation remains coordinator-only. No rebase, PR, merge or promotion.
