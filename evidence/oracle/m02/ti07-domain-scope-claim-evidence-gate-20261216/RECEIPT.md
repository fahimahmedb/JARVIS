# M02 — TI07, garde synthétique des revendications de niveau par domaine/scope

Date : 16 décembre 2026  
Statut : PASS_SCOPE_M02_TI07_SYNTHETIC_CLAIM_EVIDENCE_GATE / UNKNOWN_REAL_REFERENCE_AND_RATER_QUALITY / PARK_LEVEL_QUALIFICATION

## Objet et périmètre

Lot evidence-only distinct des revues TI04–TI06. Il traduit le contrat prospectif TI07 et les exigences d'oracle M02-TI en garde déterministe de complétude d'un dossier de revendication N1–N5 par domaine et scope.

Sources canoniques relues :
- ETAT.md, blob 0d623700e2e41e6c0e614b9c7da96c9fe708ac11.
- MANDAT.md, blob 7e70cc8ad2c11bf31135ba49f27c8f24862b2224.
- AGENTS.md, blob cc8adf9ab5ba620f242f64898aee50464778d1fc.
- docs/oracle/m02/02_BESOINS.md, blob 2fc4a35ce451dc95433289043df7932acb2cdc74.
- docs/oracle/m02/03_SFD.md, blob 1cadef94e86a5cd04505f11bfc88dbaf8e52b72.
- docs/oracle/m02/04_STRATEGIE_TESTS.md, blob c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0.
- Reçu de traçabilité INT01–08/TI01–08, blob 536ddb2200090b4fa666f09091a3d026603a39dc.

Base de branche : main @ f0c27834ae63bc7f685e2bde8942ed03d61c0b6e.

C2 demeure STOP / NON_EXECUTED. Aucun seuil numérique, corpus final, oracle historique, droit ou admission n'est modifié. Aucun lot masqué ou refusé n'a été consulté ou rejoué.

## Contrat synthétique contrôlé

- Toute revendication doit nommer un niveau, un domaine, un scope, une famille, une difficulté/horizon humain et des cas finaux inédits représentatifs.
- La référence doit être qualifiée, indépendante, ancrée dans une preuve et alignée sur le même domaine/scope. N4 requiert une référence senior ; N5 une référence experte du domaine. N5 n'est pas assimilé à un niveau globalement supérieur en direction de projet.
- Au moins deux évaluateurs humains distincts, indépendants et aveugles sont requis ; identité du candidat et ordre des variantes doivent être cachés. Un troisième évaluateur indépendant et aveugle arbitre un désaccord.
- L'accord inter-évaluateurs et son incertitude doivent être consignés avec une statistique adaptée (weighted kappa ou ICC).
- Développement, calibration et final doivent avoir des identités distinctes ; le final est verrouillé et non consulté par le candidat ni les auteurs qui ajustent.
- Le plan d'échantillonnage, le contrat de seuils, la règle de non-infériorité et la règle éliminatoire doivent être préenregistrés. Aucun seuil numérique n'est inventé par ce lot.
- Exactitude, intégrité des preuves, utilité, permissions, abstention/calibration, temps humain, ressources et rework restent des axes séparés.
- Toute défaillance critique bloque la revendication ; aucun score compensatoire ou niveau global n'est admis.
- Le verdict PASS du script signifie uniquement « dossier synthétique complet » ; il ne signifie jamais qu'un niveau est atteint.

## Test prévu et exécution réelle

Script challenge.py : 12 014 octets, SHA-256 812758d6c0e7a9f4e1305dec11b73889cbeaeee5a6035c71519376e0a0562ae1.
Commande : python3 challenge.py.
Environnement : CPython 3.13.5, Linux-6.18.64-x86_64-with-glibc2.41.
Journal run.log : 507 octets, SHA-256 d40dc0f8600ae723fc37637824137b0daba24c83299c4fb0aa4bbfc89f8c3834.

Résultat réellement exécuté : 21/21 dispositions attendues et 8/8 mutations adverses rejetées, exit 0.
Les cas couvrent notamment référence absente/non indépendante/de niveau inadapté, évaluateur unique/non aveugle, identité ou ordre visibles, désaccord sans arbitre, fiabilité sans incertitude, contamination/chevauchement du final, seuils non préenregistrés, axe manquant, revendication globale et défaillance critique.

## Challenge et limites

Contre-épreuves adverses : accepter niveau global, score compensatoire, final contaminé, évaluateur non aveugle, référence non indépendante, compensation d'une défaillance critique, désaccord sans arbitrage et ordre de variantes visible. Les huit mutations sont rejetées.

Le témoin est un contrôle de complétude de dossier sur fixtures synthétiques. Il ne qualifie aucun évaluateur humain réel, aucune référence senior/expert réelle, aucune fiabilité statistique, aucune partition finale ni aucun modèle. Les références et reçus présents dans les fixtures sont des valeurs synthétiques, non des preuves externes. Le script ne calcule aucun niveau ni score de performance ; il ne fait qu'autoriser ou refuser la complétude structurelle du dossier.

UNKNOWN_REAL_REFERENCE_AND_RATER_QUALITY ; PARK_LEVEL_QUALIFICATION. Une qualification réelle nécessite des références humaines qualifiées, une séparation effective des rôles et des partitions, un échantillon inédit préenregistré et des résultats indépendamment vérifiés. Ce lot n'autorise aucun accès au final ni lancement de modèle.

## Non-actions et décision

Aucun modèle, Hermes, Qwen, runtime, endpoint, réseau, Oracle, Quant, corpus final, holdout, projet réel, permission, service, coût, activation, merge ou patch produit n'a été utilisé ou modifié. Aucun seuil numérique n'a été ajouté ou changé. Aucun ETAT.md n'a été modifié : consolidation réservée au coordinateur. Aucun reviewer indépendant ni APPROVE formel n'est revendiqué ; branche evidence-only non fusionnée. C2 reste STOP / NON_EXECUTED.
