# M02 — réexécution primaire des contre-exemples TI CPU et valeur métier

Date : 2026-12-16. Evidence-only, scratch local, aucune modification de code produit, de seuil ou de protocole.

**Verdict :** PASS_SCOPE_M02_TI_CPU_ESTIMAND_REPRODUCTION / PASS_SCOPE_M02_TI_UTILITY_TRADEOFF_REPRODUCTION / FINDING_CPU_ESTIMAND_AMBIGUITY_PERSISTS / FINDING_CPU_GAIN_DOES_NOT_ESTABLISH_HUMAN_VALUE / FINDING_AGGREGATE_GAIN_DOES_NOT_ESTABLISH_FAMILY_NONREGRESSION / PARK_PROTOCOL_CHANGE_PENDING_DISTINCT_REVIEW.

## Pourquoi ce lot

Les reçus M02 antérieurs sont disponibles sur :
- m02/ti-cpu-estimand-balanced-recheck-20261216, reçu blob 9d41ef309d19565a4282571294793728539becfb ;
- m02/ti-utility-tradeoff-review-20261216, reçu blob b150d45115d5438c61162cec43bbf6ca405cc391, addendum CPU blob 8bf6970747c47f2a8db1ad757dd5cf0dd43d298a.

Ces branches ne contenaient que les reçus/addenda, sans script de test ni journal terminal versionné. Ce lot reproduit uniquement leurs calculs synthétiques et conserve maintenant le script et sa sortie primaire. Il ne rejoue aucun modèle ni runtime.

## Identités exactes

- Base main : 74dd4df951aa37bf465f88aa1c61d8dc70976922.
- Branche evidence-only : m02/ti-estimand-primary-recheck-20261216, créée depuis main au SHA 74dd4df951aa37bf465f88aa1c61d8dc70976922 ; commits de preuve listés séparément ci-dessus.
- Script recheck.py : blob Git 7544e61e89af186acf013c6b25d16257dee8e2d9, 2 606 octets, SHA-256 b6b137a9e174a2080336c8b9f8e536051ddbd4f349d633da3d2bfc33e6d876c4, commit a391336b37f4fb20c4b5b1df0318de6c8047efcd.
- Journal recheck.log : blob Git faac060e176c65f1c355f0a59a849fc461764a18, 777 octets, SHA-256 5489b5271b679481c0dabb71841c32a9be5f7c211fe147de6b0671b3f1e88dad, commit 0ed4b05bf2326691c1d87e785bfe0fd921a27ad3.

Les deux blobs ont été relus depuis GitHub et correspondent aux SHA Git recalculés localement.

## Environnement et exécution

- CPython 3.13.5 ; SciPy 1.17.0.
- Exécution locale : python3 /mnt/data/m02_ti_quality_recheck_20261216.py, sortie capturée dans recheck.log.
- Aucun réseau, aucun appel de modèle, aucun corpus réel, aucun Oracle, Quant, Hermes, Qwen ou service.
- Le script reprend les designs et formules publiés dans les deux reçus sources et ajoute des assertions sur les signes des estimands et les bornes bootstrap.

## Résultats effectivement reproduits

### CPU — plan équilibré

- 72 paires, 6 familles, 12 missions par famille ; référence totale 6 660 CPU-s, candidat 7 530 CPU-s.
- Moyenne des réductions relatives par mission : **+44,1667 %**.
- Réduction du coût total : **−13,0631 %**.
- Bootstrap diagnostique stratifié, 10 000 réplications, seed 20261216 :
  - macro : IC percentile 95 % [39,3056 %, 48,0556 %] ;
  - ratio des sommes : IC percentile 95 % [−16,3221 %, −1,8519 %].
- Les six familles ont les mêmes signes dans ce témoin : macro positif, ratio des sommes négatif.
- Assertions : PASS.

### Valeur humaine et non-régression familiale

- Contre-exemple A : 240 missions fictives, qualité binaire identique, CPU candidat économisé de 18 à 22 % (moyenne 20 %), mais 11 minutes humaines supplémentaires par mission, soit 2 640 minutes / 44 heures. Borne inférieure calculée : −1,525281 %.
- Contre-exemple B : 600 observations fictives, 70 discordances favorables et 10 défavorables ; différence agrégée +10 %, borne inférieure 6,164904 %, mais la sixième famille régresse de 10 points ; les cinq autres gagnent chacune 14 points.
- Assertions : PASS 2/2.

## Interprétation et décision

1. La stratification équilibrée ne choisit pas l'estimand : moyenne des gains relatifs par mission et réduction du total CPU répondent à deux questions différentes. Le résultat dépend de la finalité et des poids pré-enregistrés.
2. Un gain CPU ne démontre pas une réduction du temps humain ni une valeur métier ; les minutes humaines actives et le wall-time doivent rester des mesures distinctes.
3. Un gain agrégé ne démontre pas une non-régression de chaque famille ; publier les strates et conserver les critères éliminatoires par domaine.
4. Aucun seuil, poids, estimand primaire, marge humaine ou marge de régression n'est choisi par ce lot. Les contre-exemples ne sont pas des données produit et ne justifient aucune modification rétroactive.

**Décision :** conserver les findings et PARK_PROTOCOL_CHANGE_PENDING_DISTINCT_REVIEW avant tout gel QA de PR #5. Aucun PASS de campagne, niveau N4/N5, gain réel, qualification de modèle ou revue indépendante formelle n'est revendiqué.

## Limites et non-actions

- Calculs synthétiques déterministes uniquement ; les intervalles bootstrap sont diagnostiques, pas confirmatoires.
- Aucun test M03-T11/TI08 n'a été rejoué ; leurs limites de provenance/terminal restent telles que consignées séparément dans ETAT.
- Aucun modèle, Hermes, Qwen, benchmark réel, corpus final, holdout, runtime, Oracle, Quant, C2 ou lot masqué consulté/exécuté.
- Aucun changement de code produit, main, ETAT.md, PR #5, seuil, permission, service, coût, activation ou admission.
- Ce reçu est une réexécution méthodologique M02, pas un APPROVE de PR #5 ni une revue distincte.
