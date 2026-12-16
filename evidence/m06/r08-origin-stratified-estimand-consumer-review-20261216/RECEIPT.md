# M06 — revue consommatrice R08 : sélection intra-origine et estimand (16 décembre 2026)

**Disposition :** `PASS_SCOPE_M06_SYNTHETIC_WITHIN_ORIGIN_ESTIMAND_ARITHMETIC_RECHECK` / `FINDING_WITHIN_ORIGIN_SELECTION_MECHANISM_REQUIRED` / `UNKNOWN_TRUSTED_EXECUTION_TIMESTAMP_AND_RUNNER_CUSTODY` / `PARK_CONTRACT_ADOPTION_AND_PRODUCT_PROMOTION`.

## Identité et continuité

- Sujet R08 : branche `support/r08-origin-stratified-estimand-sampling-design-20261216`, HEAD `9bf305e54ccd05f0f34fd534cce2d9c380aa24c2`, base exacte `main@23c222c0f35469c5dc1853d95865d6403aeaaad7`.
- Revue M06 basée sur le main courant au démarrage : `c6db823e0d81d625f02af6b4caa8f1d886eff4b9`. Aucun rebase, merge, PR ou changement de code produit.
- Référentiel M06 relu : `docs/oracle/m06/BA_L10_EXPERTISE.md` blob `1813c4fd3fd009ad108883f30754d21f74f4b8b8` et `docs/oracle/m06/RECETTE.md` blob `03f994012608fbc9913fa9678c62018127d563aa`.
- Artefacts exacts relus par Git blob : `PRE_REGISTERED.md` `83af771f821c2c3105417f81068f8df124ed0fe7`, `PRE_REGISTERED.json` `e205d18061d6746c37a8ed56dc226c554bf70bbc`, `witness.py` final `342fc0c811fc65cfc89efebf340f9bbeb7a7dd50`, `RESULTS.json` `ee2ef87267ee6e29adc2586a601fc749929f0d7c`, `terminal.log` `f5d6d58851c90f64ba5153322aa0a5c718236ff0`, `RECEIPT.md` `3f2c986c91628e9315a8072f1f99585f7425be25`, `SHA256SUMS` `f2ae48b82e0e87d0120f2d39827452b931c7cdca`. Le manifeste SHA-256 a été lu ; M06 n'a pas recalculé tous ses SHA-256 dans ce lot.
- Entrées antérieures réutilisées : R08 `origin-budget-oversubscription` résultats blob `6f039086b6bb6d2651c8ad0ba1920dcbcc1a4968` ; revue M06 correspondante blob `c103a520eadb50a334acb5f8cdc79ae81475c6aa` ; supplément R08 sur l'estimand du commentaire #7758364379. Aucun de ces tests n'a été rejoué.

## Chronologie et custody

La chaîne Git de la branche montre :
- `4a4a85de3836a164d9ca64b3d7c255a9c694c225` — pré-enregistrement Markdown (03:53:11Z) ;
- `db0c5f1f89c9310a62ac7e15f508d9bc7b7dff28` — pré-enregistrement JSON (03:53:13Z) ;
- `8d10e72f5b444252b862f9c383ce49d7024c07d8` — premier témoin publié (03:54:48Z) ;
- `c49da7d80a0374171dfc8d26764ef0a28fb77677` — témoin final republié (03:55:27Z) ;
- `c99a9f90d94ed98de8b9eb23c742c00cb8366175` — résultats (03:55:43Z) ;
- `d7ecedb7ead9b7ed110b062f9c89ef3f0e23e28b` — métadonnées terminal (03:56:19Z) ;
- `d45f6fcd97e3c91c3afd16f747650abdb6fe8df3` — reçu (03:57:00Z) ;
- `9bf305e54ccd05f0f34fd534cce2d9c380aa24c2` — manifeste SHA-256 (03:57:08Z).

Le pré-enregistrement est bien antérieur, dans l'ascendance Git, aux commits du témoin, des résultats et du journal. Toutefois `terminal.log` ne contient ni heure d'exécution ni hash du fichier témoin exécuté. Le blob du témoin diffère entre le commit de test initial (`a7bbb80e1a7f97f3739253077b2c1bb33bda80ba`) et le blob final (`342fc0c811fc65cfc89efebf340f9bbeb7a7dd50`) par la suppression d'une seule ligne vide ; aucune différence de logique n'est visible. La déclaration du reçu selon laquelle le blob final correspond aux octets exécutés n'est pas liée par un hash dans le terminal. Les dates Git sont des métadonnées producteur, pas une attestation d'horloge tierce. **Le contenu préenregistré est épinglé avant les artefacts de résultat ; l'heure réelle du run et la custody exacte du runner restent UNKNOWN.** Le résultat n'est donc pas qualifié de confirmatoire indépendant.

## Recalcul arithmétique M06

M06 a effectué un recalcul indépendant en CPython 3.13.5 avec `Fraction` et `math.comb`, sans lancer `witness.py` ni rejouer les 12 tests R08.

Population finie : A = 540 éléments / 54 erreurs (10 %) ; B = 60 / 30 (50 %) ; total = 600 / 84. L'estimand fixé est le risque individuel pondéré par la population : poids A = 9/10, B = 1/10, risque réel = **7/50 = 14 %**.

- Même quota 450 A / 50 B et mêmes poids cibles : ordre alterné (45 erreurs A, 25 B) = **14 %** ; ordre B corrélé aux résultats (45 A, 30 B) = **15 %** ; différence exacte **1/100 = 1 point**.
- B recensé, 440 A / 60 B : estimation brute **37/250 = 14,8 %** ; estimation pondérée cible **7/50 = 14 %** ; différence **1/125 = 0,8 point**. Les poids d'allocation 88/12 ne sont pas les poids cibles 90/10.
- A seul, 500 A / 0 B : taux brut 10 %, mais estimand global **UNKNOWN** faute de couverture de B.
- SRS stratifié 450 A / 50 B : espérance pondérée exacte 14 % ; variance finie **28243/795025000** ; erreur-type **0,005960257464** (≈ 0,596 point).
- Probabilité SRS de tirer les 30 erreurs B dans un échantillon de 50 parmi 60 : **805/2020042 ≈ 0,000398506566**, donc inférieure à 1/1000.

Les cinq valeurs décisives concordent avec `RESULTS.json`. Le calcul M06 est un contrôle arithmétique indépendant, pas une nouvelle campagne ni une reproduction du runner.

## Challenge et interprétation

- Le résultat soutient le contre-exemple mathématique : quotas fixes et poids cibles ne suffisent pas si la sélection intra-origine est déterministe et corrélée à l'issue.
- Le tri par résultat est volontairement adversarial ; il ne prouve pas qu'un caller JARVIS réel applique cet ordre. Aucune politique d'allocation, quota ou seuil n'est sélectionné.
- Le SRS fournit une espérance et une variance théoriques ; aucun tirage aléatoire n'a été exécuté. L'incertitude d'un plan déterministe à probabilités d'inclusion inconnues ne peut pas être remplacée par cette variance SRS.
- Exigence minimale candidate à transmettre aux propriétaires M02/M03 : rapporter séparément (1) population cible, endpoint et estimand/poids cibles ; (2) quotas, tailles et poids d'allocation observés par origine ; (3) mécanisme intra-origine et probabilités d'inclusion/sélection ; (4) estimations brutes et pondérées avec incertitude adaptée au plan. Couverture nulle d'une strate cible, ou mécanisme d'inclusion non identifiable, implique `UNKNOWN` pour la portée globale ou son incertitude — jamais imputer zéro.
- L'identité familiale, la dépendance en grappes, la custody, la causalité K0 et la qualité réelle restent des dimensions distinctes déjà traitées dans leurs reçus respectifs ; ce lot ne les ferme pas et ne doit pas les fusionner.
- La revue M06 est une consommation de rôle distincte, mais les artefacts Git proviennent du même principal connecté ; ce n'est pas une identité reviewer indépendante ni une review GitHub formelle.

## Décision et limites

`PASS_SCOPE_M06_SYNTHETIC_WITHIN_ORIGIN_ESTIMAND_ARITHMETIC_RECHECK` : le contre-exemple et les calculs sont acceptés dans cette portée synthétique. `UNKNOWN_TRUSTED_EXECUTION_TIMESTAMP_AND_RUNNER_CUSTODY` demeure. `PARK_CONTRACT_ADOPTION_AND_PRODUCT_PROMOTION` : M02/M03 conservent l'autorité sur tout contrat normatif ou intégration ; aucune politique ni seuil n'est modifié ici.

Aucun modèle, corpus réel, holdout réel/masqué, Oracle, Quant, runtime, scheduler, service, projet réel, credential, permission, coût, code produit, main, STOP ou activation touché. Aucun test R08 rejoué. C2 reste `STOP/NON_EXECUTED` ; N4/N5 restent `BLOCK` ; F29 gain et adoption restent UNKNOWN/PARK.
