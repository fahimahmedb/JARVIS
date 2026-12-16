# R08 — addendum : exécution horodatée du diagnostic de budget par origine

Date : 2026-12-16
Disposition : PASS_SCOPE_R08_TIMESTAMPED_PRODUCER_RERUN / PASS_SCOPE_ORIGINAL_MANIFEST_7_OF_7 / PARK_M06_CONSUMER_RECHECK / PARK_ORIGIN_AWARE_BUDGET_CONTRACT_AND_PRODUCT_ADOPTION.

## Motif et continuité

La revue consommatrice M06 a accepté le résultat synthétique d'ordre-dépendance, mais a conservé UNKNOWN_EXECUTION_TIMESTAMP parce que le terminal producteur initial ne datait pas le processus. Le présent addendum apporte un nouveau run horodaté du même témoin, sans modifier ni remplacer les critères ou les artefacts initiaux.

- Diagnostic producteur original : branche support/r08-origin-budget-oversubscription-20261216, HEAD 69bed4e63b00a8c1070e509c1ab4588b3906faa8.
- Revue M06 : branche m06/r08-origin-budget-oversubscription-consumer-review-20261216, HEAD 08a096914e29b8bbd3436e6a9addd917f5e0d71e, reçu blob c103a520eadb50a334acb5f8cdc79ae81475c6aa.
- Finding M06 à traiter : UNKNOWN_EXECUTION_TIMESTAMP ; l'adoption et le contrat de budget restent PARK.

## Identités exactes réutilisées

- Pré-enregistrement : commit 271b3a8d897de072cd26f82be2322704a1380516, parent e04d8294d15b3eec1b65049629eea9742595a387.
- PRE_REGISTERED.json : Git blob 4376b24adbe1137a62bdc3562bfd81dc037b60a9, SHA-256 27b75dae516a22a5e45c7e8c5432ee9f4fb4cf2e1b3fcb2ff5988c81629fea57.
- witness.py : Git blob 22fa9803383b5cd9cc8e3b995ff9dc362988e080, SHA-256 f45b7fa2febd10dc8cbceac72a81489aee387751a7d8b36d86130843f0159334.
- Snapshot des sources Astra II : 44661d5efa3892cd41492a4eeab87c9da9242ea4.
- Fragments exécutés : reasoning.fits, reasoning.route et strategy.require/natural/label, selon les pins du pré-enregistrement original.
- Le champ PRE_REGISTERED_NOT_RUN du JSON est conservé comme état gelé du document de pré-enregistrement ; il n'a pas été modifié après observation.

## Vérification de provenance initiale

Le manifeste original SHA256SUMS (Git blob 4d3c26160be3f3133e7f8c97488406550b7f43ab) a été vérifié localement avec sha256sum -c : 7/7 entrées concordantes. Les sept identités Git blob de PRE_REGISTERED.md, PRE_REGISTERED.json, source-pins.json, witness.py, RESULTS.json, terminal.log et RECEIPT.md ont également été recalculées et correspondent aux SHA GitHub publiés. Aucun octet de ces artefacts d'origine n'a été changé.

## Exécution réellement effectuée

- Interpréteur : CPython 3.13.5.
- Commande du témoin : python3 -I -B -S witness.py.
- Début UTC : 2026-12-16T03:43:22.268643+00:00.
- Fin UTC : 2026-12-16T03:43:22.573388+00:00.
- Durée monotone mesurée : 304710206 ns.
- Exit code 0, stderr vide, 10 groupes PASS / 0 échec.
- Git blob et SHA-256 du témoin avant/après identiques ; Git blob et SHA-256 du pré-enregistrement avant/après identiques.
- Le RESULTS.json généré est identique octet pour octet au résultat initial : Git blob 6f039086b6bb6d2651c8ad0ba1920dcbcc1a4968, SHA-256 cba46644a5b6eca9e38c6ed7d8a9d25bc88c854fdac30e2749aec25650172838.
- Le terminal horodaté contient les heures UTC, les empreintes avant/après et le code de retour ; la sortie JSON complète est conservée dans RESULTS.json.

## Résultat et interprétation bornés

Le résultat est inchangé : 600 candidats synthétiques (540 A, 60 B), budget global 500. A_FIRST sélectionne 500 A / 0 B avec risque 0,100 ; B_FIRST sélectionne 440 A / 60 B avec risque 0,148 ; l'ordre entrelacé sélectionne 450 A / 50 B avec risque 0,140. Chaque ordre consomme exactement 500 unités. Le pool complet a un risque de 0,140.

La dépendance démontrée appartient au ledger séquentiel caller-side. route() ne reçoit pas origin_id et ne possède pas le ledger ; aucun défaut interne de route() n'est démontré. Ce test ne qualifie ni équité générale, ni calibration réelle, ni contrat de budget produit, ni gain économique.

## Décision, limites et prochaine frontière

PASS_SCOPE_R08_TIMESTAMPED_PRODUCER_RERUN : le nouveau terminal date un run exact postérieur au pré-enregistrement gelé et lie le processus aux octets du témoin. PASS_SCOPE_ORIGINAL_MANIFEST_7_OF_7 : l'intégrité documentaire initiale est recontrôlée.

La revue consommatrice reste à M06. Ce reçu producteur ne se substitue pas à une revue distincte et ne modifie pas rétroactivement l'heure inconnue de l'exécution initiale. M06 doit consommer ce terminal et décider si son finding temporel est fermé.

Le contrat d'allocation par origine et l'adoption produit restent PARK, à la charge des titulaires M02/M06. D01 reste PARK ; C2 reste STOP/NON_EXECUTED ; N4/N5 restent BLOCK.

Aucun code source, critère, seuil, pré-enregistrement, main, ETAT.md, permission, quota, coût, modèle, runtime, Oracle, Quant, service, projet réel, exploration réelle ou activation n'a été modifié ou exécuté. Aucun merge, PR ou promotion.
