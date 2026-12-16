# R08 — reporting des probabilités d'inclusion par origine

Date : 2026-12-16.

## Verdict

- **PASS_SCOPE_R08_INCLUSION_REPORTING_ARITHMETIC_11_OF_11**
- **PARK_M06_CONSUMER_REVIEW_AND_PRODUCT_ADOPTION**
- **UNKNOWN_SAMPLING_DESIGN_AUTHENTICATION**
- **NO_CHANGE_REQUIRED_TO_PRODUCT**

Candidat arithmétique evidence-only pour séparer estimand, allocation, probabilités d'inclusion, taux brut, estimateur pondéré et diagnostic d'incertitude. Ce n'est ni un contrat normatif ni une intégration.

## Identité et continuité canonique

- Rôle : R08, sans élargissement de mandat.
- Branche : **support/r08-origin-inclusion-reporting-contract-20261216**
- Base exacte : **main@b3a7da5613deccb6b9f4ebb9757163fce2624b38**
- HEAD avant ce reçu : **05e00f8bfd34fa10f8e8f191583c9b8cb32a32ae**
- Main courant à la dernière réconciliation : **b383251a9770df01646e171c17058504c86f60cc**, ETAT blob **455fda8d7078506ef5ed91d973f3078718a69342**. MANDAT blob **7e70cc8ad2c11bf31135ba49f27c8f24862b2224** et AGENTS blob **cc8adf9ab5ba620f242f64898aee50464778d1fc** inchangés.
- Compare branche → main : 10 commits propres / 12 commits derrière, merge-base **b3a7da5613deccb6b9f4ebb9757163fce2624b38**. Le diff ne contient que six fichiers ajoutés sous evidence/r08/origin-inclusion-reporting-contract-20261216/. Aucun code produit, main, ETAT, PR, rebase ou merge modifié.

Les blobs canoniques épinglés au pré-enregistrement sont MANDAT **7e70cc8ad2c11bf31135ba49f27c8f24862b2224**, AGENTS **cc8adf9ab5ba620f242f64898aee50464778d1fc**, ETAT de base **c6181fce137bc2e29bff1dcb66cbcfb857ada89f**, rôle R08 **dca4f3642864aa91672afc2a27b417a28858fcbd** et stratégie M02 TI **c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0**.

## Pré-enregistrement, challenge et exécution

- Pré-enregistrement commité avant exécution : commit **a1d82cbcb2b89cc16cf0b152a260c60c5d2689ec**, blob **8598701c49ea327b1fed9840fc8c2aa95d612c17**.
- Runner final : commit **b222cfac42b78d973b850fae1e8c9989f0a87b54**, blob Git **3bf6babca10c1600a97ba26f624ef451495b985a**, SHA-256 **b9b08aa56e76364bf7b4b5e7cd4185da5339ae8c0d343be7474df80730cc4886**.
- Le premier commit de runner **bb1738fa6064bb3ddbc09105ce0e6045a9a18911** a été remplacé avant toute exécution. Le challenge préalable avait trouvé un contrôle absent n_h ≤ N_h et un libellé de variance trop fort. La correction minimale a ajouté la borne d'échantillon et renommé le résultat en pairwise_formula_value ; provenance, positivité pour la population entière et adhérence au plan sont explicitement false.
- Commande réellement exécutée : **python3 -I -B -S /tmp/jarvis-r08-origin-inclusion-witness.py**.
- Environnement : CPython 3.13.5, Linux 6.18.64 x86_64, glibc 2.41.
- Résultat : exit 0, 11 tests exécutés, 11 PASS, 0 échec. Le Git blob du runner a été vérifié avant exécution.
- Vérification d'intégrité : **sha256sum -c SHA256SUMS** a retourné 4/4 OK sur runner, terminal, résultats et pins.

## Résultat exact

Fixture synthétique, deux strates A/B, poids cible 1/2 et 1/2, populations 4 et 2, échantillon 2 et 1 :

- taux brut observé : **1/3** ;
- taux brut A/B : **1/2** et **0/1** ;
- estimateur pondéré de Horvitz–Thompson conditionnel aux probabilités de premier ordre : **1/2** ;
- valeur de la formule pairwise sur les seules unités observées : **3/16** ;
- statut : **CONDITIONAL_PAIRWISE_FORMULA_VALUE_NOT_QUALIFIED**.

Contre-exemple de challenge : la formule pairwise peut donner **-2**. La valeur négative est conservée et signalée **UNUSABLE_NEGATIVE_PAIRWISE_FORMULA_VALUE**, jamais ramenée artificiellement à zéro.

Les tests confirment également :
- couverture absente d'une strate cible ou probabilité de premier ordre manquante → estimateur global UNKNOWN ;
- probabilités pairwise absentes ou hors bornes → pas de valeur de formule ; le point estimé conditionnel est conservé si ses probabilités de premier ordre sont disponibles ;
- permutation de l'ordre des observations → sortie identique ;
- booléens, probabilités flottantes, poids non normalisés et échantillon supérieur à la population → rejet.

## Limites scientifiques et d'autorité

Le résultat pairwise_formula_value n'est pas une variance de population qualifiée. Les bornes pairwise sont des contrôles nécessaires, non une preuve de cohérence d'un plan complet. Le runner n'authentifie ni les probabilités fournies, ni leur source/custody, ni l'adhérence du mécanisme réel, ni la positivité conjointe de toutes les paires de la population. Aucun écart-type, intervalle, p-value, calibration, causalité, fairness ou gain opérationnel n'est revendiqué.

Le taux pondéré est lui aussi conditionnel aux probabilités fournies ; il ne démontre pas leur correspondance avec un plan effectivement exécuté. Données exclusivement synthétiques et arithmétiques. Aucun modèle, corpus réel/masqué, holdout, réseau, runtime, Oracle, Quant, service, credential, projet réel, permission, dépense, quota ou seuil touché.

## Réconciliation des preuves parallèles

Le lot R08 précédent support/r08-origin-stratified-estimand-sampling-design-20261216 @ 9bf305e54ccd05f0f34fd534cce2d9c380aa24c2 a désormais deux reçus M06 de consommation :
- m06/r08-origin-stratified-estimand-consumer-review-20261216, reçu blob **4fb06efd7e3806a64a4b5c8d7fdbf9eadb0412d3** ;
- m06/r08-origin-stratified-estimand-sampling-consumer-review-20261216, reçu blob **1b14a3e7197e4c69b6684c5cd48b5939337992c8**.

M06 confirme le contre-exemple de dépendance à l'ordre intra-origine et que les poids cibles ne corrigent pas une sélection corrélée à l'issue. M06 maintient UNKNOWN sur l'ordre/probabilités de sélection réels et PARK pour l'adoption du contrat et la promotion produit. La revue du lot R08 précédent ne vaut pas revue du présent candidat.

R08 a publié un rerun distinct, branche support/r08-origin-stratified-estimand-timed-rerun-20261216 @ **49328c2b25af5b48ff1c0bd5c4534b790e50b178**, commentaire #7758945081 : 12/12, exit 0, début/fin producteur rapportés et hash du runner final vérifié pour ce nouveau processus. Ce rerun n'est pas une qualification du présent candidat.

Au contrôle post-run, aucune branche/revue M06 de origin-inclusion-reporting-contract-20261216 n'a été trouvée. Activité de l'ancien fil R08 : UNKNOWN. Les publications R08 récentes prouvent une activité du rôle, pas l'identité ni la quiescence de l'ancien fil ; aucune exclusivité n'est revendiquée.

## Artefacts et empreintes

- Pré-enregistrement : blob **8598701c49ea327b1fed9840fc8c2aa95d612c17**.
- Runner : blob **3bf6babca10c1600a97ba26f624ef451495b985a**, SHA-256 **b9b08aa56e76364bf7b4b5e7cd4185da5339ae8c0d343be7474df80730cc4886**.
- Terminal : blob **e97f6ae680b980af505c9eabd3358d48dc6d838e**, SHA-256 **c8952dfaa2866dc6fd3a7fcc3c894edfd0ac1c42f4a67fbb494d830ee64ed80e**.
- Résultats : blob **6a33d16add71cef0711b1fd23725ef181e35964c**, SHA-256 **634cf42c5958b004623548d8d8d06f781b4529aaa5544eeb3186e4093ed9320a**.
- Pins : blob **34b8af8ce3318fe8cd8d2b95e4823411e2f006e6**, SHA-256 **73412275433be4cecd87093d98e58b84000590d7d9a6d1a32931b5bd7abee779**.
- SHA256SUMS : blob **10628e35392619205884e7a84542a716007d4aaa**, SHA-256 **5b862c9e765d22f50aa72a04639e957ec12cc3c6bb37d575bb0904f5c539855e**.

## Décision et prochaine action

Conserver le candidat strictement en evidence-only. Ne pas ouvrir de PR, merger, rebaser, modifier ETAT ou intégrer un helper. C2 demeure STOP/NON_EXECUTED, N4/N5 demeurent BLOCK. Aucun STOP, droit, service, code produit, Oracle, Quant, coût ou activation modifié.

Prochaine action précise : revue indépendante M06 de ce candidat, puis décision M02 sur l'éventuel contrat de reporting. R08 ne s'auto-qualifie pas et ne décide pas de l'adoption.
