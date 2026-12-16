# R08 — pré-enregistrement du candidat de reporting par probabilités d'inclusion

Date : 2026-12-16. DEV-only, calcul exact, aucun modèle ni donnée réelle.

## Question et périmètre

À partir d'un estimand fini explicitement pondéré par origine, un calcul de reporting peut-il séparer :
1. le taux brut observé ;
2. l'estimation pondérée conditionnelle aux probabilités d'inclusion de premier ordre ;
3. une valeur de formule de variance calculée uniquement si les probabilités d'inclusion conjointes des paires observées sont fournies et cohérentes ?

Ce lot est un candidat arithmétique destiné à éclairer M02/M06. Il ne crée ni contrat propriétaire, ni politique d'échantillonnage, ni schéma produit, ni intégration. Il ne remplace pas la revue M06 encore due sur le reçu R08 de stratification par origine.

## Identités exactes et sources épinglées

- Branche evidence-only : `support/r08-origin-inclusion-reporting-contract-20261216`.
- Base exacte à la création : `main@b3a7da5613deccb6b9f4ebb9757163fce2624b38`.
- `MANDAT.md` blob `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`.
- `AGENTS.md` blob `cc8adf9ab5ba620f242f64898aee50464778d1fc`.
- `ETAT.md` blob `c6181fce137bc2e29bff1dcb66cbcfb857ada89f`.
- Rôle R08 blob `dca4f3642864aa91672afc2a27b417a28858fcbd`.
- Stratégie M02 TI blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`.
- Reçu R08 de stratification `support/r08-origin-stratified-estimand-sampling-design-20261216@9bf305e54ccd05f0f34fd534cce2d9c380aa24c2`, reçu blob `3f2c986c91628e9315a8072f1f99585f7425be25`.
- Revue M06 antérieure `m06/r08-independence-family-estimand-consumer-review-20261216@ec11785add706e860b52c0558cc22782072f14c0`, reçu blob `70d7ae38ab24f307cb63701a07681fe9b1005fbe`. Elle couvre quatre autres artefacts R08 ; elle ne vaut pas revue du nouveau lot de stratification.
- Runner publié avant exécution : `witness.py`, blob Git `3bf6babca10c1600a97ba26f624ef451495b985a`.

Le main a avancé après la création de la branche. Aucun rebase/merge n'est prévu pour ce lot evidence-only ; l'identité de base ci-dessus est conservée.

## Hypothèses et règles pré-enregistrées

- H1 : pour chaque strate cible couverte, avec (N_h>0), (W_h>0), (sum_h W_h=1) et probabilités de premier ordre exactes (0<\pi_i\leq1), l'estimateur de Horvitz–Thompson pondéré est calculable comme
  [
  \widehat{R}=\sum_h\frac{W_h}{N_h}\sum_{i\in s_h}\frac{y_i}{\pi_i}.
  ]
- H2 : une valeur de formule de variance n'est calculée que si toutes les paires d'unités observées disposent d'une probabilité conjointe exacte, positive et respectant les bornes nécessaires. Cette valeur reste explicitement non qualifiée tant que la source des probabilités, l'adhérence du plan et la positivité pour la population entière ne sont pas attestées.
- H3 : sans couverture d'une strate cible ou sans probabilité de premier ordre pour chaque unité observée, aucune estimation pondérée globale n'est retournée.
- H4 : l'ordre des observations ne change aucun résultat.
- H5 : une valeur de formule négative est conservée et signalée comme inutilisable ; elle n'est jamais ramenée artificiellement à zéro.
- Le taux brut et l'estimation pondérée sont deux sorties distinctes. Aucun clipping à [0,1], score global, p-value, intervalle de confiance ou revendication de calibration n'est autorisé.

## Matrice de tests et critères d'acceptation

Le runner doit exécuter exactement 11 tests :
1. fixture nominale : brut (1/3), pondéré (1/2), formule de variance (3/16) ;
2. probabilités conjointes absentes : garder le point estimé conditionnel, incertitude UNKNOWN ;
3. couverture nulle d'une strate cible : estimation pondérée UNKNOWN ;
4. probabilité de premier ordre manquante : estimation pondérée UNKNOWN ;
5. probabilité conjointe hors bornes : formule de variance UNKNOWN, point estimé conservé ;
6. permutation de l'ordre des observations : sortie identique ;
7. formule de variance négative : conserver (-2), statut inutilisable ;
8. booléen utilisé comme outcome : rejet ;
9. flottant utilisé comme probabilité : rejet ;
10. poids cibles dont la somme n'est pas exactement 1 : rejet ;
11. échantillon plus grand que la population de sa strate : rejet.

Réussite uniquement si les 11 tests passent, exit 0, et les fractions restent exactes (aucun flottant dans les calculs).

## Challenge préalable et correction minimale

Avant pré-enregistrement, la revue du runner a trouvé deux risques matériels :
- absence initiale de contrôle (n_h\leq N_h) ;
- nom initial « variance_estimate » trop fort, car les seules paires observées ne démontrent ni la positivité conjointe pour toute la population ni l'adhérence au plan réel.

Correction avant toute exécution : ajouter le contrôle de taille et renommer la sortie en `pairwise_formula_value`, avec les trois attestations de provenance/positivité/adhérence explicitement fixées à `false`. Le résultat de formule reste non qualifié. Aucun test n'avait encore été exécuté.

## Limites fixes

Le runner ne peut pas authentifier les probabilités fournies, l'identité réelle des unités, la lignée/custody, le plan d'échantillonnage, l'indépendance des origines, ni l'absence de biais de sélection. Les bornes pairwise sont des contrôles nécessaires, pas une preuve de cohérence d'un plan complet. La valeur de formule utilise uniquement les paires observées et n'est pas une variance de population qualifiée. Pas de SE, intervalle, inférence, calibration, fairness, gain ou résultat de production.

Aucun modèle, réseau, corpus réel/masqué, holdout, runtime, Oracle, Quant, service, credential, projet réel, permission, dépense, seuil, quota, code produit, main, ETAT, PR ou activation ne sera touché. C2 reste STOP/NON_EXECUTED ; N4/N5 restent BLOCK.

## Prochaine action après exécution

Publier le terminal exact, le manifeste de hashes et le reçu. Laisser M06 effectuer la revue indépendante et M02 décider de tout contrat statistique/TI. R08 ne s'auto-qualifie pas et ne demande aucune intégration.
