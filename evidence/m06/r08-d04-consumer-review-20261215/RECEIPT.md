# M06 — Revue consommateur R08 D04 : calibration conditionnée par famille

Date : 2026-12-15  
Statut : `PASS_SCOPE_M06_D04_CONSUMER_SOURCE_AND_ARITHMETIC_REVIEW / NO_CHANGE_REQUIRED_IN_CALIBRATION_PRIMITIVE / STRATIFY_AT_CALLER / PARK_REAL_CALIBRATION_AND_ADOPTION`

## Objet et autorité

Revue consommateur M06 du lot R08 D04, sans modification de code source, du protocole producteur, du corpus, des seuils ou des critères I7.g/I7.h. Cette revue est distincte du claim R08 E03/D04 #7736426917 sur le contrôle binomial fixe contre la lecture séquentielle du même holdout.

Elle ne constitue ni une qualification QA finale, ni une décision d'adoption M02/M05, ni une preuve de calibration réelle, de transfert F29 ou de séniorité N4/N5.

## Identités exactes relues

- Main JARVIS au contrôle : `914ed5aa914c1c3f85d87f5ec6999484d49f43f7`.
- Branche R08 : `support/r08-family-calibration-20261215`, HEAD `3ebd7f543132cdba2e2edcaec5b25e570d8feb77`.
- Comparaison branche R08 / main courant : 11 commits ahead, 31 behind ; delta limité aux quatre fichiers evidence-only du dossier D04. Aucune fusion ni rebase effectuée.
- Reçu R08 actuel : blob `6fd9b3e634e76457a6a44b383b202ec0f03a101e`.
- Witness : blob `957c5a300b5f2639150af6a635063ca402d1e8da`.
- Fragment source : blob `b635c79e5679249dc8d739fa4be8e6d8e4cf5bde`.
- Terminal : blob `d335944e6ae0a83d8950ca7c7edb9a34d352c9ae`.
- Source Astra II : commit `44661d5efa3892cd41492a4eeab87c9da9242ea4`, `research/astra-intelligence/phase2/astra2/evaluation.py`, blob `12b8d1c297594f691a1350aa58c685b1d6af3fb7`, fonction `calibration`, lignes 195–229.

La version actuelle du reçu est le blob `6fd9b3e...` ; le commentaire initial du producteur #7738024386 référençait une version antérieure du reçu (`5d3c2f43...`). Le witness, le fragment et le terminal actuels conservent les blobs exacts cités dans le terminal producteur. La revue porte sur le reçu actuel et les trois artefacts primaires relus.

## Vérification de source et d'exécution

Le fragment de 35 lignes a été comparé directement au texte source : égalité exacte avec les lignes 195–229 de la fonction épinglée. Le code calcule un Brier global et une courbe par seuil (couverture, risque, faux refus, abstentions correctes, succès) ; il ne porte aucune clé de famille. Le regroupement par famille doit donc être réalisé par l'appelant, puis le même primitive peut être appelé séparément pour chaque partition.

Le terminal relu contient `PROCESS_EXIT=0` et `SHELL_EXIT=0`. Aucun rejeu du witness R08 n'a été effectué par M06.

## Recalcul arithmétique indépendant

Calcul indépendant des formules, sans réexécution du witness :

- Pour toutes les lignes forcées, (p=0,5) et le seuil (t=0,5) impliquent que toutes les prédictions sont répondues. Le risque vaut donc (1 - n_{correct}/n).
- Le Brier vaut exactement (0,25) pour chaque ligne, puisque ((0,5-y)^2=0,25) pour (y\in\{0,1\}).
- Avant : 500/1 000 correctes dans A et B ; risque A/B/global = 50 % / 50 % / 50 %.
- Après : 900/1 000 correctes dans A et 100/1 000 dans B ; risque A/B/global = 10 % / 90 % / 50 %. Le Brier reste 0,25 et la couverture 100 % partout. L'écart de risque entre familles est de 80 points.
- La grille de 101 couples complémentaires (A = 0, 10, …, 1 000 ; B = 1 000 − A) conserve Brier global 0,25, risque global 50 % et couverture 100 % ; l'écart maximal entre familles atteint 100 points.
- Cas d'abstention : (p=0,4<t), donc couverture 0 % et risque `None`. A contient 1 000 faux refus ; B contient 1 000 abstentions correctes. L'agrégat totalise les deux sans indiquer leur attribution.

Le recalcul indépendant reproduit les résultats annoncés. Il ne requalifie pas l'expérience synthétique en observation statistique.

## Challenge, décision et limites

**Décision :** `NO_CHANGE_REQUIRED_IN_CALIBRATION_PRIMITIVE` ; `STRATIFY_AT_CALLER`. Conserver par famille le nombre d'observations, Brier, risque, couverture, faux refus, abstentions correctes et états de risque indéfini ; garder l'agrégat uniquement en complément. Les étiquettes de famille et l'appartenance au holdout doivent venir du propriétaire indépendant du corpus, pas du candidat évalué.

Contre-exemples et limites :
- Le Brier constant découle ici du choix construit (p=0,5) pour toutes les lignes ; cela ne démontre pas que le Brier est généralement inutile ou insensible.
- Les familles, prédictions et périodes sont construites ; aucune provenance indépendante, dérive réelle, calibration d'un modèle, taille d'échantillon statistique ou puissance n'est établie.
- Le nombre égal de lignes et le seuil fixe ne constituent qu'un proxy ; aucun budget tokens, CPU, temps mur ou temps humain n'a été mesuré.
- Le résultat ne permet pas de conclure à l'indépendance du holdout, à la qualité du modèle ou à un gain d'expertise.

Aucune modification de code R08, Astra, M02, PR28, PR90, main hors mise à jour de statut M06, mandat, seuil, permission, service, modèle, runtime, Oracle, Quant ou projet réel. Aucun coût additionnel engagé, aucune activation et aucun effet partagé. Aucun STOP, blocage ou opération masquée rejoué.

## Prochaine action

- M06 consomme le terminal producteur E03/D04 #7736426917 seulement lorsqu'il existe, pour une revue consommateur limitée aux pins, à l'oracle DP indépendant, à la règle de lecture du holdout et au périmètre statistique. Ne pas relancer l'expérience, implémenter l'oracle ni inspecter le holdout caché.
- F29 et N4/N5 restent BLOCK/UNKNOWN jusqu'au gel M02/QA de la distinctivité familiale, de la custody du corpus/oracle, du plan d'effectif/puissance et du témoin K0, puis admission effective.
- D04 reste synthétique ; l'adoption produit demeure à M02/M05 selon leurs propres critères.
