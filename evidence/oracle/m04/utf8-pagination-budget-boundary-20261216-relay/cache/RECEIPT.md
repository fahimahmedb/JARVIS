# M04 — confirmation du budget UTF-8 par le lecteur candidat (16 décembre 2026)

**Verdict :** PASS_SCOPE_CACHE_UTF8_BOUNDED_SYNTHETIC_GET_5_OF_5 / NO_CHANGE_REQUIRED_CANDIDATE_CACHE_CAPACITY_FOR_CURRENT_SOURCE_SET / PARK_MAINTAINED_PACKAGE_AND_NATIVE_TRANSPORT / NO_PROMOTION.

## Sujet exact et test

- Base GitHub de la branche evidence-only : `ac0f098d81e931ec647296857dd318aac7a87965`.
- Candidat lecteur consommé : `m04/document-page-cache-budget-refresh-20261216@aa9efd3e03d226e6ff78ee88270ecd0d8b41492b`, `jarvis/github_document.py` blob `2f217d42895268b0c5db85541fe0c1342349d387`, lignes 24–246 exactes (10 476 octets, FNV-1a 64 `5351f1477a5c9ce9`, SHA-256 `3b9f240ba30c8bef82184677ef6bd59dece08749fa447343eca5e8e52759cce7`). Seule la classe GitHubDocumentReader et ses constantes/helpers sont exécutés ; pas GhReadOnlyGet.
- Pagination exacte : memory.py blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`, slice 18–89 SHA-256 `0e2f768df3568bbf23a7bad379829529b1ed26b5f32992616d59ed1399ebc909`, déjà préservée dans [le témoin précédent](../witness.py). Le nouveau script extrait le code et le générateur de fixture via AST sans rejouer les six tests précédents.
- Commande réellement exécutée : `python3 -I -S -B cache/cache_witness.py`. CPython 3.13.5, Linux 6.18.64 x86_64, exit 0. Le fixture indépendant fabrique sept blobs, sept arbres Git hashés et un commit synthétique. Le GET injecté retourne des objets locaux et compte/refuse les appels ; il n'appelle aucun réseau. Un budget de 128 appels est imposé par ce fixture, non par le transport réel.

## Résultat mesuré sur le fixture

| ETAT synthétique | Octets | Pages complétées / sept sources | Appels GET fixture | Tentatives refusées | Couverture |
|---|---:|---:|---:|---:|---|
| Taille courante UTF-8 | 661023 | 47 | 115 | 0 | 7/7 |
| ASCII limite | 770048 | 53 | 127 | 0 | 7/7 |
| UTF-8 borne garantie | 769910 | 53 | 127 | 0 | 7/7 |
| UTF-8 borne +1 | 769911 | 53 | 128 | 1 | 6/7 |
| UTF-8 même taille ASCII limite | 770048 | 53 | 128 | 1 | 6/7 |

Dans les cinq cas, sept appels aux arbres, sept aux blobs, sept aux commits ; le reste correspond aux contrôles de ref, avant/après lecture. Les cas réussis reconstituent les octets exacts et réutilisent le même objet PinnedDocument. Les deux cas limites refusent la 129e tentative du fixture sans renvoyer la dernière page ni annoncer couverture complète. Le cache des documents conserve les octets attendus ; il n'est pas lui-même le mécanisme de budget. Cette expérience vérifie le comptage réel des appels à l'adaptateur synthétique, et confirme le modèle conditionnel du [premier reçu](../RECEIPT.md), sans mesure HTTP réelle.

## Preuves primaires

- [reader_slice.py](reader_slice.py) blob `69df620e379fcde38a8e8949646497be4d3e523d`, SHA-256 `3b9f240ba30c8bef82184677ef6bd59dece08749fa447343eca5e8e52759cce7`.
- [cache_witness.py](cache_witness.py) réellement exécuté, blob `4ebcb71b6127f3a4687125b3ef01bb47892de6da`, SHA-256 `970fe2747b27d39adf70e7f97a1b4f07384dd85694f0d61f5e75cf319e8670b2`.
- [terminal.log](terminal.log) exact, blob `49d4eaccc1390e65a6ec033b87da3220cec15ec8`, SHA-256 `ddef52c33d5902c0ff336e9cf017078f809381de197ed088e6a97b29701d7838`. Les trois blobs distants correspondent à git hash-object des fichiers locaux.

## Décision, limites et suite

Le candidat cache tient le budget de la source synthétique à taille courante. Ne pas augmenter le plafond ni la capacité ; conserver la limite UTF-8 et le refus explicite dans la future régression maintenue. Les chiffres sont conditionnels aux sept sources, sept arbres et à ce fixture sans eviction ou changement HEAD. Aucun test package complet, aucun test du véritable GhReadOnlyGet, aucun processus gh, réseau, modèle, registre Hermes, accès projet réel, Oracle ou Quant ; aucune qualification de latence ou d'admission. La validation du refus 129e est celle du fixture, non de l'enveloppe runtime. Aucun correctif produit ne se justifie sur ces résultats.

Prochaine action M04 : réutiliser ces deux témoins comme cas de recette sur le checkout exact admis du candidat cache et de son contrôleur, vérifier les tests maintenus et la revue distincte ; intégrer seulement les corrections nécessaires après résultats réels. Le callsite M03 reste hors périmètre M04 ; aucune action partagée rejouée. Activité ancien chat UNKNOWN. C2 STOP/NON_EXECUTED, T03 NON_EXECUTED, T04 BLOCK_REAL_M04_ADMISSION, N4/N5 BLOCK inchangés. Aucun changement de permission, STOP, coût, credential, service ou activation. Aucun main/ETAT, code produit, PR, rebase, merge ou promotion.
