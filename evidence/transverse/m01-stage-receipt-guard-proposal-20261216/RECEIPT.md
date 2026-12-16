# Transverse — proposition de garde des reçus de staging M01

Date : 16 décembre 2026  
Verdict : PASS_SCOPE_TRANSVERSE_M01_STAGE_RECEIPT_GUARD_PROPOSAL / BLOCK_STAGE_RECEIPT_TRUST_UNTIL_M01_CONSUMES_AND_QUALIFIES / PARK_ORACLE_REPAIR_EXECUTION

## Sujet et base exacte

- Main relu : d2f0235f8e636a1106008ac59e32316682d63e48 ; ETAT.md blob 8a042ab4f5fd0ba15b82e11861bee315f28616fa.
- Candidat M01 relu : branche m01/oracle-repair-parent-trust-20261216, HEAD bf8700dd294a21607f097d2582e10ad04cd87556.
- Source candidate exacte : deploy/oracle_m01_repair.sh, blob cfdbb0ccec6bb735aeefd1609da2814c05a949ed.
- Test maintenu existant : tests/test_m01_repair_log_paths.sh, blob c59add1b6bc4a37320b1566fc678880be9116269.
- PR105 reste OPEN/DRAFT, HEAD 314c0503f2227571432f6c7f342ab8c9efc0fd82 sur m01/oracle-repair-log-isolation-20261216 ; cette proposition ne modifie pas cette PR.
- Finding transverse antérieur : commentaire #7756710481 ; réconciliation #7756786500 ; branche evidence-only support/transverse-m01-stage-receipt-trust-20261216, HEAD f8b50087ba0bf40ea08c00090a864a170931535f.

Le main actuel a une autre version du script (blob 9606b416a15d033617bc7bb57057ebd3dd657677). La proposition vise exclusivement le candidat M01 blob cfdbb0c ; elle n'est pas applicable à main par simple copie et ne vaut pas intégration.

## Finding conservé

Le candidat vérifie la forme lexicale de STAGE, rejette les liens symboliques finaux STAGE et STAGE/var, puis lit STAGE/var/*. Le lecteur Python vérifie actuellement le type, le symlink et la taille, mais ne lie pas le stage, son répertoire var ni les reçus à l'identité qui les lit.

Le test transverse antérieur a montré qu'un propriétaire étranger pouvait modifier oracle-stage.log dans un STAGE/var qui lui appartenait, puis que le lecteur exécuté sous l'identité appelante acceptait le contenu. Le retest #7756786500 ferme seulement le finding distinct du var local de RUN_DIR ; il ne ferme pas ce résidu STAGE/var. Les métadonnées réelles du stage Oracle et l'identité réelle du producteur restent UNKNOWN.

## Correction minimale proposée — sans modification du code M01

Le fichier proposed.patch ajoute au lecteur intégré :
1. contrôle du parent immédiat de STAGE : répertoire réel, propriétaire root ou EUID appelant ; si groupe/autres peuvent écrire, sticky bit obligatoire ;
2. contrôle de STAGE et STAGE/var : répertoires réels, possédés par l'EUID appelant, sans écriture groupe/autres ;
3. contrôle de chaque reçu : fichier régulier, possédé par l'EUID appelant, sans écriture groupe/autres, taille maximale inchangée de 4 MiB.

Cette règle suppose que le producteur du staging et le lecteur utilisent le même EUID. M01 doit vérifier cette identité sur la chaîne réelle avant adoption. Si le producteur légitime utilise un autre UID, ne pas élargir à un propriétaire arbitraire : l'identité de producteur de confiance doit être explicitement liée et testée.

## Vérification réellement exécutée

Environnement scratch local : Linux x86_64, UID 0, Bash 5.2.37, CPython 3.13.5, Git 2.47.3, /usr/bin/setpriv.

Commande : python3 -I -S -B test_stage_receipt_guard.py. Résultat : 10/10 PASS, exit 0 :
- stage privé nominal accepté ; écriture étrangère UID 1001 refusée ;
- stage étranger mutable refusé ;
- STAGE/var étranger refusé ;
- parent immédiat étranger refusé ;
- parent inscriptible sans sticky refusé ;
- parent root sticky accepté ;
- var inscriptible par groupe refusé ;
- reçu d'un propriétaire étranger refusé ;
- reçu group/world-writable refusé ;
- var symlink refusé ;
- reçu supérieur à 4 MiB refusé.

git apply --check puis git apply ont également réussi sur un fixture contenant exactement le fragment source GitHub des lignes 80–88 du candidat. Ce contrôle valide l'applicabilité du hunk au fragment exact, pas au checkout complet. SHA-256 : proposed.patch 0722ef889d7773edc29cbcfa757fe19e163659add2c0bff3d384a7e5728b823d ; stage_receipt_guard.py cceb8b86f15c4c4e765de6426b14cfbeb40504d8133002b7f90a60c2ec0987f5 ; test_stage_receipt_guard.py e69b54385194785fd4a0f113f0ae213f0fe289d0eabf71550aa0182d9cd3a6b7 ; terminal.log ecc20453b0369a206548201647e125066d6e34c700b32d6dbe0e60e24ebbe629.

## Limites, effets et propriétaire

- Test limité au helper de garde et à un fragment source exact ; script M01 complet et suite maintenue complète NON_EXECUTED.
- Le check lstat puis read_text n'est pas atomique : une course par le même EUID/root reste UNKNOWN ; aucune garantie contre un processus compromis sous la même identité.
- Seul le parent immédiat du stage est contrôlé ; les ancêtres plus hauts et les métadonnées réelles du chemin Oracle ne sont pas inspectés.
- Aucun hôte Oracle, service, timer, modèle, réseau, secret, credential, fichier Quant, permission, STOP, ressource ou coût touché.
- Aucun code M01, branche M01, PR105, main ou ETAT modifié. Aucun merge, promotion, activation ou admission revendiqué.

M01 reste propriétaire de l'implémentation, du test maintenu, de la qualification de la chaîne de staging et de toute décision d'intégration. Prochaine action proposée : examiner le patch sur son propre candidat, confirmer l'EUID du producteur, ajouter le test de régression au test maintenu et exécuter uniquement dans son scratch DEV autorisé. L'exécution du script complet et toute réparation Oracle restent PARK jusqu'aux admissions propres à cet effet.


## Addendum — supersession par le candidat M01 (16 décembre 2026)

M01 a publié son propre correctif sur m01/oracle-repair-stage-receipt-trust-20261216, HEAD 749dde7b078ea87f65cbfaa9e708955ec90a6d6a. Source courante blob 0b0f9df85358e13f1c2345301c7737cccec4d261 ; test courant blob 107f1154ad149661b7e248106378602973be2427.

Ce candidat ajoute un préflight Bash et un lecteur Python alignés ; il exige désormais l'EUID exact du lecteur pour STAGE, STAGE/var et les quatre reçus, tandis que le parent immédiat peut être root ou EUID. Cette politique et ce correctif appartiennent à M01.

Décision sur la présente branche : PARK_SUPERSEDED_BY_M01_CANDIDATE. Ne pas cherry-pick, recopier, merger ni intégrer proposed.patch. Le 10/10 PASS de ce reçu reste limité au helper autonome et au fragment source ; il ne qualifie pas le candidat M01.

À la dernière lecture, le reçu et TEST.log M01 étaient encore épinglés aux anciens blobs et à l'ancienne règle root-or-caller ; finding transmis dans le commentaire #7757069567. M01 doit actualiser son reçu/log et exécuter son test maintenu sur le HEAD exact. Aucun code M01, PR105, main, ETAT, permission, STOP, service, Oracle ou Quant modifié par ce relais.

## Addendum — exécution indépendante du harness M01 sur le source exact

Le 16 décembre, Transverse a exécuté le fichier de test maintenu courant du candidat M01, sans exécuter le script de réparation :
- source exact : blob 0b0f9df85358e13f1c2345301c7737cccec4d261 ;
- test exact : blob 107f1154ad149661b7e248106378602973be2427 ;
- commande : bash tests/test_m01_stage_receipt_trust.sh deploy/oracle_m01_repair.sh ;
- environnement scratch : Linux x86_64, UID 0, Bash 5.2.37, Python 3.13.5, setpriv ;
- résultat : 33 PASS, 0 FAIL, exit 0.

Le harness exécute bash -n sur le script complet, puis extrait uniquement validate_stage_receipts et le lecteur Python pour les tests synthétiques cross-UID. Il n'appelle pas le script de réparation, sudo, systemctl, le service modèle, Oracle, ni Quant. Le log exact est M01-TEST-REVIEW.log, SHA-256 d97a2f956e7e467d0d20cc655d19628d20bb58d2468edac7be5985b3fce4f9bd.

Cela ferme, dans cette portée seulement, l'absence d'exécution du test maintenu sur le source exact et l'absence de bash -n complet. Cela ne qualifie ni l'exécution du script, ni le producteur EUID réel, ni les métadonnées du stage Oracle, ni la course same-UID/root. Le résultat doit être consommé par M01 dans son reçu canonique ; aucune promotion ou admission n'est déduite.

La proposition de patch de cette branche reste PARK/SUPERSEDED par le candidat M01.