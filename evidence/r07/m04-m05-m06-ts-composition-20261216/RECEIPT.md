# R07 — composition M04 → M05 → M06 sur le PR94 courant

Date : 16 décembre 2026

**Verdict :** PASS_SCOPE_R07_M04_M05_CURRENT_PR94_TO_M06_TRANSFER_DEV_ONLY / BLOCK_TRUSTED_M03_ORIGIN_AND_M04_UNIQUE_REGISTRY_SCOPE / PARK_NATIVE_BINDER_AND_FULL_ROUTE.

## Objet et anti-doublon

Nouvelle composition indépendante, limitée à un scratch DEV local, entre :
1. le producteur documentaire M04 réel (jarvis.hermes_document.document_result) ;
2. le lecteur/parser TypeScript M05 exact du HEAD courant de PR94 ;
3. le vérificateur de transfert M06 exact, avec le vérificateur de citation et son chargeur de manifeste amont.

Les reçus R07 précédents avaient validé séparément M04→M05, M05 core/state et M05→M06. Celui-ci réunit ces surfaces dans une même exécution et consomme le nouveau parser PR94. Il ne rejoue ni PR73–75, ni les anciens témoins M04→M05, ni le témoin Hermes→M04→M06.

Le changement M05 matériel depuis le reçu précédent est m05-consultation-summary.ts : ancien blob 52728b0d…, nouveau blob 3731b430… sur PR94 HEAD 5c10589d…. Le nouveau parser vérifie désormais la sûreté des segments de chemin (validDocumentPath).

## Identités et réconciliation

- Dépôt : fahimahmedb/JARVIS.
- main au test : 34e5c529415888a414590573e1763ec422a5a781.
- main à la publication : 50457640daf028da66825a42f35ee0cff31c56fa.
- Entre ces deux HEAD : 14 commits, 0 en retard ; seuls ETAT.md et evidence/m06/i7c-v14-source-availability-20261216/RECEIPT.md ont changé. Aucun des blobs source consommés par ce test n'a changé.
- PR94 : toujours OPEN/DRAFT, branche support/m05-projection-contract-bounds-20261215, HEAD 5c10589d4ce4f1b090fd0d11d3ca7a5db040137c, base cd93b92726967176acaf8b21e164db1eb5bcfa2e. Aucun merge ni modification par R07.
- Sources M04/M06 : pins exacts et SHA Git recalculés dans source-pins.json.
- M05 : m05-consultation-core.ts blob 3199bb1029367c2a2d446aaf3c827e304f358c06 ; m05-consultation-summary.ts blob 3731b4306767f8c4592f65c8c0a6f54d77aedb56.
- Hermes upstream : release 750c82d8c6ea29fe0d431cd71d4baef86692eb64, manifeste et sources.py épinglés ; le chargeur exact a été exercé pendant la vérification de citation.
- Vérification locale finale : 13/13 Git blob IDs source et 10/10 SHA-256 d'artefacts concordants.

## Exécution réelle

Environnement : MacBook-Air.lan, Python 3.13.7, Node v24.22.3, 4 CPU logiques. Scratch unique : /tmp/jarvis-r07-m05-m06-ts-compose-20261216-0317.

Commande : bash run_all.sh — EXIT_CODE=0 (voir green.log).

### M04

Import des modules exacts jarvis.core, jarvis.model, jarvis.memory et jarvis.hermes_document. Exécution de document_result avec un grant, un reader et des octets entièrement synthétiques, sans transport.

- Document : 32 977 octets, 3 segments/pages.
- 3 recherches distinctes produites.
- Vérification complète des pages réussie.
- Blob synthétique : 66f10e66ca4508dab768a6646533ba4c5110394d.
- SHA-256 source : f1e638a4d3fcbb5cecc0df2bafba00cfb4979ae45e4d417d9976356b37ba1ae0.

### M05 — HEAD PR94 actuel

Exécution des deux modules TypeScript exacts via Node, avec un fetcher synthétique unique (/api/status), sans HTTP réel.

- Vue loading → ready, un seul appel au fetcher, empreinte locale calculée.
- Parser : 3 recherches acceptées ; controllerCoverage=COMPLETE_VERIFIED, modelCoverage=EXCERPTS_ONLY.
- modelReceipt, ownerReading, businessVerdict, freshness, execution, stop_barrier, quiescence et verified_completion restent UNKNOWN.
- ../private.txt et docs//fixture.md sont refusés ; docs/fixture.md est accepté.
- L'acceptation d'une projection ne prouve ni origine M03, ni fraîcheur, ni autorité.

### M06 — transfert et citation

Exécution des modules M06 exacts m06_l10_transferred_receipt_dev.py et m06_l10_receipt_dev.py, de recovered_skill_guards.py et du chargeur amont vérifié par manifeste.

- Callback strict dérivé des champs d'autorité M05 UNKNOWN : refus TRANSFER_AUTHORITY_NOT_CURRENT avant transfert.
- Callback permissif explicitement test-only, limité au grant et au chemin synthétiques : le vérificateur confirme la couverture et la citation exacte, mais retourne toujours claim_status=UNKNOWN et authority_granted=false.
- Hash de page altéré : refus DOCUMENT_COVERAGE_SEGMENT_HASH.
- Citation absente du texte lié : refus QUOTE_NOT_IN_BOUND_TEXT.
- Révocation au dernier contrôle : refus TRANSFER_AUTHORITY_NOT_CURRENT (4 appels du callback).

## RED et correction minimale

Le premier lancement s'est arrêté avant l'exécution M05 : le harnais tentait d'affecter globalThis.crypto, propriété en lecture seule sous Node 24.22.3. Ce RED est conservé dans red-run-1.log. Correction limitée au harnais : utiliser le WebCrypto global natif, sans modifier les sources M04/M05/M06. Le run suivant et le run capturé dans green.log sont PASS, exit 0.

## Décision, limites et propriétaires

- PASS_SCOPE_R07_M04_M05_CURRENT_PR94_TO_M06_TRANSFER_DEV_ONLY : cette composition synthétique précise est exécutée.
- BLOCK_TRUSTED_M03_ORIGIN_AND_FRESHNESS : aucun vrai snapshot M03 ni provenance fiable/fraîche du scope n'a été consommé.
- BLOCK_M04_UNIQUE_REGISTRY_SCOPE : la revue M06 courante conclut que le contrôleur M04 candidat ne fournit pas encore le scope unique, possédé par le contrôleur, requis par le binder Hermes. Ce test n'exécute pas le registre Hermes natif.
- PARK_NATIVE_BINDER_AND_FULL_ROUTE : aucun checkout complet JARVIS, contrôleur M04 complet, transport réel, modèle, service Oracle/Quant, interface iPhone ou projet réel n'a été exécuté.
- C2 demeure STOP/NON_EXECUTED. Aucun STOP, droit, grant, service, fichier produit, PR, skill actif, installation, déploiement, activation ou coût n'a été modifié.
- Aucun gain F29, expertise, autonomie, N4/N5 ou usage produit n'est revendiqué.

**Prochaine action utile :** reprendre le raccord natif seulement après disponibilité des contrats propriétaires M03 (origine/fraîcheur du scope) et M04 (scope Hermes unique et cycle de vie exclusif), puis exécuter la régression checkout complet M04 et faire consommer les preuves exactes par M06. Ne pas remplacer ces contrats par le callback synthétique de ce témoin.

## Artefacts

- source-pins.json : HEADs, PR94, 13 blobs source, runtime et limites.
- SHA256SUMS : empreintes des scripts, fixtures, résultats et journaux.
- compose_m04.py, m05_compose.mjs, compose_m06.py, run_all.sh : témoin reproductible.
- fixture.json, m05_result.json, m06_result.json : entrées et sorties synthétiques.
- green.log, red-run-1.log : exécutions conservées.
- verify_pins.py : vérification des blobs et artefacts.