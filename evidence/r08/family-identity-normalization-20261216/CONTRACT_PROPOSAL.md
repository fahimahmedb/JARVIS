# R08 — complément : identité canonique des libellés de famille

**Statut :** proposition DEV issue d'un challenge synthétique ; non gelée, non intégrée, non adoptée.  
**Portée étroite :** identité d'une famille utilisée pour une revendication de transfert hors famille. Ce document ne décide pas si l'unité d'inférence est `origin` ou `family`.

## Décision bornée

`REJECT_TEXT_NORMALIZATION_AS_FAMILY_IDENTITY` / `UNKNOWN_CANONICAL_FAMILY_IDENTITY_AND_CUSTODY` / `NO_CHANGE_REQUIRED_TO_ASTRA_SOURCE` / `PARK_CONSUMER_INTEGRATION_AND_ADOPTION`.

Le normaliseur peut aider à l'affichage ou à la recherche, mais ne doit pas servir de preuve d'identité familiale. Le candidat R08 existant peut garder son contrôle d'unicité de chaîne exacte comme garde syntaxique ; il ne prouve ni l'identité canonique d'une famille ni l'indépendance statistique.

## Position par rapport au lot R08 préexistant

Le lot `support/r08-independence-unit-contract-20261216` @ `e5d69639a030129280beca837977889dd651397c` traite déjà le contre-exemple de dépendance malgré des `origin` et `family` distincts, et distingue `origin` (candidat unité d'échantillonnage) de `family` (groupe de transfert/généralisation). Son reçu `35e6b87c479cdcbb4773d87de0ea899d38e7cf52` et son témoin `7c0b0a308fa77d6611fb241f4fb5b3bcf70570cd` ont été lus sans rejeu.

Le présent challenge est un complément strictement différent : il demande si une normalisation du texte `family` peut fournir une identité canonique pour les partitions de transfert. Il ne répète pas le contre-exemple binomial, ne choisit pas l'unité statistique et ne modifie pas le contrat précédent.

## Preuves de départ

- Astra II `astra2/evidence.py`, blob `137383196ff4c4dc61f27bf937859edf06decdf5` : `Episode` expose `origin: str` (commenté « independent parent, not attempt id ») et `family: str`. `validate_episode` ne contrôle que les types et un prédicat générique de libellé.
- `transfer()` vérifie que chaque `origin` est nouveau et que chaque `family` n'appartient pas à discovery. Il n'avait pas de set de familles déjà rencontrées dans le holdout ; ce contre-exemple de doublon familial a été exécuté et confirmé par M06.
- Le candidat combiné R08, reçu initial blob `11ad50f321d828ed145747cf87531bb5846b1445` ; addendum final blob `63188f19695b01a5e2e89d9d67636b0eaf839576`, ajoute une unicité de chaîne exacte et combine le garde familial avec la suppression du p conditionnel en cas de perte-VETO. Son runner blob `ee260230590870b1ba6f9e0706615378f02e3c8e` rapporte 8/8 PASS. Il conserve explicitement l'alias de casse `holdout-family` / `HOLDOUT-FAMILY` comme contre-exemple.
- La stratégie M02-TI actuelle, blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`, exige des partitions par famille mais ne définit pas dans le texte consulté un namespace canonique, un registre d'affectation, une source de lignée ni un régime de custody.

## Résultat du challenge de normalisation

Matrice synthétique de neuf paires, six normaliseurs, CPython 3.13.5 / Unicode 15.1.0 :

| Méthode | Faux négatifs | Faux positifs | Zéro erreur ? |
|---|---:|---:|---|
| N0 égalité exacte | 6 | 1 | Non |
| N1 strip + casefold | 5 | 2 | Non |
| N2 NFC + casefold | 4 | 2 | Non |
| N3 NFKC + casefold | 3 | 2 | Non |
| N4 NFKC + casefold + retrait U+200B | 2 | 2 | Non |
| N5 namespace + N4 | 2 | 1 | Non |

NFC/NFKC récupèrent certaines équivalences syntaxiques ; NFKC ne résout ni les caractères invisibles, ni les homographes inter-écritures, ni les alias sémantiques. Ajouter une suppression ad hoc de U+200B ne traite que ce cas. Ajouter un namespace évite une collision de libellé local entre registres, mais le casefold peut toujours fusionner deux identifiants opaques distincts dans un registre explicitement sensible à la casse.

**Conclusion expérimentale :** aucune méthode testée ne satisfait simultanément les neuf cas synthétiques. Cette conclusion est limitée à la matrice pré-enregistrée ; elle ne prétend pas démontrer une impossibilité mathématique pour toute fonction imaginable. L'identité sémantique et la provenance ne sont pas contenues dans le seul texte du libellé.

## Proposition minimale pour une famille de transfert — à décider par M02

1. Séparer `origin_id` (parent indépendant candidat, selon le contrat R08 préexistant), `family_ref` (groupe de transfert/généralisation) et `display_label` (texte libre non autoritatif).
2. Représenter `family_ref` comme un identifiant opaque et stable, qualifié par un `registry_namespace`. Ne pas calculer cette identité en normalisant `display_label`.
3. L'affectation `origin_id → family_ref` provient d'un manifeste de lignée versionné et immuable, préparé avant les partitions par un gardien indépendant du candidat et des auteurs de corrections. Épingler les octets exacts du manifeste, son schéma, sa version, la source snapshot et les références de lignée.
4. Si le contrat de transfert exige une partition « unseen family », affecter une famille entière à une seule partition (discovery, validation ou final) avant toute observation. Cela ne transforme pas automatiquement `family_ref` en unité d'inférence.
5. L'unité statistique (`origin` ou cluster) reste celle que M02 décide séparément dans son contrat, avec les conditions de provenance/indépendance du lot R08 préexistant. Ne pas compter des observations comme indépendantes sur la seule base d'un libellé ou d'un flag appelant.
6. Si l'affectation, la source de lignée, le gardien, la séparation d'accès ou les journaux de custody ne sont pas vérifiables indépendamment : `UNKNOWN/BLOCK`, aucune affirmation de transfert hors famille et aucune p-value présentée comme preuve de généralisation.
7. Le consommateur traite `status=VETO` avant tout nombre statistique. La suppression de p en cas de VETO côté producteur est une défense supplémentaire, pas un remplacement du contrôle status-first demandé à M02/M03.

## Challenge du remède proposé

Un hash ou une signature garantit au mieux l'intégrité des octets et l'identité du signataire ; cela ne prouve pas que le regroupement est vrai. Un manifeste peut attribuer deux `family_id` différents à deux origins issus de la même lignée sous-jacente. Une vérification d'unicité des IDs et du SHA du manifeste accepterait alors à tort deux familles. Il faut donc une règle de lignée justifiée par des sources, un gardien réellement distinct, une séparation d'accès observable et une revue indépendante du mapping ; le dépôt privé ou le manifeste seul ne prouvent pas la custody.

Ce challenge de limite est une déduction sur le contrat proposé, pas une preuve d'une mauvaise affectation dans un corpus réel. Aucun corpus, F7, holdout masqué, solution ou oracle final n'a été consulté.

## Responsabilités et limites

- **M02 :** décide le contrat de transfert et l'unité statistique, les partitions, la puissance et les seuils TI ; propriétaire de l'intégration B/E et du consommateur VETO.
- **M03/M04 :** restent propriétaires des sources d'identité et de provenance lorsqu'elles relèvent de leurs composants.
- **M06 :** revue distincte des preuves et de la consommation ; ne rejoue pas les témoins déjà exécutés sans contradiction matérielle.
- **R08 :** fournit ce complément et son témoin DEV ; ne gèle pas le contrat M02, ne qualifie pas ni n'approuve seul son candidat.

Aucun changement des sources Astra, du code produit, des critères, des seuils, du corpus, des permissions, des services, de l'Oracle, de Quant, du runtime, des coûts, des STOP ou de l'ETAT canonique. C2 reste `STOP/NON_EXECUTED` ; N4/N5 `BLOCK`. Intégration et adoption restent `PARK`.
