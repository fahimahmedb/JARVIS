# M04 — frontière UTF-8 du budget documentaire (relais, 16 décembre 2026)

**Verdict :** PASS_SCOPE_UTF8_PAGINATION_BUDGET_BOUNDARY_6_OF_6 / FINDING_ASCII_SIZE_CEILING_NOT_A_GENERAL_UTF8_PAGE_ORACLE / NO_CHANGE_REQUIRED_CURRENT_CAPACITY / PARK_TRANSPORT_AND_PACKAGE_QUALIFICATION / NO_PROMOTION.

## Identités et périmètre

- Base GitHub exacte `main@ac0f098d81e931ec647296857dd318aac7a87965`; ETAT blob `b90ba54543e43a473ffb9950f8fc3514ed8bbd03`.
- Pagination `jarvis/memory.py` blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`, lignes 18–89 transférées sans modification (2 961 octets ASCII, FNV-1a 64 `abd051d1b9202b7b`, SHA-256 `0e2f768df3568bbf23a7bad379829529b1ed26b5f32992616d59ed1399ebc909`). Les constantes/Refusal/digest de core sont transcrites depuis blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.
- Test de parcours ASCII existant : candidat `m04/document-page-cache-budget-refresh-20261216@aa9efd3e03d226e6ff78ee88270ecd0d8b41492b`, `tests/test_m04_github_reader.py` blob `2ef949d8ada1b226f8c357cbaad5feada4faac18`. Il construit volontairement des octets ASCII et utilise ceil(size/16384). Ce test est correct pour ces fixtures ASCII ; le constat ne l'invalide pas.
- Reçu de budget antérieur : `m04/document-page-cache-current-main-reconciliation-20261216@679abe6163fac9975fc9a2cf03012965175710e7`, addendum blob `e424dcea190772acae83fb0e6540b29412785b37`. Pas de rejeu des tests déjà acquis (contrat lease 4/4, tests maintenus scope 11/11, Store synthétique 5/5).

## Test réellement exécuté

`python3 -I -S -B witness.py`, CPython 3.13.5, Linux 6.18.64 x86_64, exit 0. Six cas synthétiques exécutent le vrai fragment de segmentation, vérifient la reconstruction exacte, le hash, les limites et la contiguïté. Les nombres GET sont calculés selon le modèle conditionnel du cache candidat (7 chemins non vides, 7 arbres uniques, six autres sources d'une page, aucun miss supplémentaire), pas mesurés.

| Cas ETAT synthétique | Octets | Pages ETAT | GET modélisés |
|---|---:|---:|---:|
| ASCII à la limite | 770048 | 47 | 127 |
| UTF-8 valide, même taille | 770048 | 48 | 129 |
| UTF-8, borne garantie | 769910 | 47 | 127 |
| UTF-8, borne +1 | 769911 | 48 | 129 |
| ASCII, limite +1 | 770049 | 48 | 129 |
| UTF-8, taille du snapshot actuel | 661023 | 41 | 115 |

Les coupures non finales font au minimum 16381 octets, la dernière au maximum 16384. Pour garantir au plus 47 pages, la borne serrée démontrée est 46*16381+16384=769910 ; le témoin réalise une 48e page dès 769911. Le seuil de 47 pages ETAT suppose les six autres sources à une page et le modèle GET constant ; ne pas en faire un seuil global produit.

- [witness.py](witness.py) réellement exécuté, blob `d36d3d54ffd254d45b905cc1fb9a87806c782e5e`, SHA-256 `12023607c18c22dce0a2818ca10dad9471b28154e98178cb8b1a3c45e638c5b2`.
- [terminal.log](terminal.log) exact, blob `2a19dac14132185ada2f55497f7f7633f265d493`, SHA-256 `9d1f1c6209740483095edc26e8018aa5a870a1670cf37ca0ee0a2d684057b527`. Les deux blobs distants ont été relus et concordent avec git hash-object local.

## Réconciliation au snapshot épinglé (calcul, non test package)

| Fichier | Blob | Octets UTF-8 | Pages selon coupures |
|---|---|---:|---:|
| MANDAT.md | 7e70cc8ad2c11bf31135ba49f27c8f24862b2224 | 9306 | 1 |
| ROADMAP.md | 5acf037462fd33c29af5c11c6bb14769a6a65a80 | 9702 | 1 |
| ETAT.md | b90ba54543e43a473ffb9950f8fc3514ed8bbd03 | 661023 | 41 |
| docs/oracle/reuse/CAPABILITES.md | 292b90a097f14dd2f5811b6e38d1507a2f32f4c2 | 13688 | 1 |
| docs/lot-06/03_SFD.md | a870ee27a87c52ef059841e33320a7b4b483a857 | 1219 | 1 |
| evidence/lot-06/DELIVERY.md | 01998dc3f3549690076524bd1a617465b5f13f19 | 559 | 1 |
| evidence/lot-06/tests-focused.log | 2dba354fc995cfc58b8f44f3fd752fc71442d236 | 565 | 1 |

Sept fichiers lus au SHA épinglé ; calcul des octets et coupures par points de code UTF-8. Total 696062 octets / 47 pages ; GET modélisés 21+2*47=115 ; marge 13 sur 128 ; marge cache 352514 octets sur 1 MiB. Le jeu reste admissible au modèle de budget, sans prouver le transport, le cache en runtime ou le temps mural. Le test maintenu de la branche refresh est à 686105 octets / 46 pages / 113 GET ; il reste un fixture figé, non un oracle de croissance.

## Décision et prochaine action

Ne pas augmenter le budget, modifier le cache ni réécrire la fixture uniquement parce que main a grandi. Ajouter le cas UTF-8 de frontière à la prochaine régression maintenue du cache, utiliser les pages effectivement produites plutôt que ceil(size/16384) pour les contenus non ASCII, et mesurer les GET sur le fixture de transport admis. Une preuve package/transport complète et la revue distincte restent dues. Le test de fragment n'est ni un test du cache ni une admission.

Branche evidence-only, aucun changement produit, main, ETAT, autre rôle, runtime, service, credential, Oracle, Quant, projet réel, permission, dépense ou activation. Activité de l'ancien chat M04 UNKNOWN ; aucun effet partagé ou terminal antérieur rejoué. C2 STOP/NON_EXECUTED, T03 NON_EXECUTED, T04 BLOCK_REAL_M04_ADMISSION, N4/N5 BLOCK inchangés. Aucun accès réel admis par le reçu.
