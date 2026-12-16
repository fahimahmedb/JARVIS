# M06 — revue consommatrice R08 : sélection intra-origine et estimand stratifié

Date : 2026-12-16. Consommation d'un nouveau lot R08 ; aucun test producteur rejoué.

## Verdict

`PASS_SCOPE_M06_ORIGIN_STRATIFIED_DESIGN_CONSUMED` /
`FINDING_WITHIN_ORIGIN_ORDER_DEPENDENCE_IN_FIXED_QUOTA_FIXTURE` /
`FINDING_TARGET_WEIGHTS_DO_NOT_REPAIR_OUTCOME_CORRELATED_SELECTION` /
`UNKNOWN_EXECUTION_TIMESTAMP_FOR_THIS_R08_RUN` /
`UNKNOWN_PRODUCTION_WITHIN_ORIGIN_ORDER_AND_INCLUSION_PROBABILITIES` /
`PARK_REPORTING_CONTRACT_AND_PRODUCT_ADOPTION` /
`NO_PROMOTION`.

## Canon, non-duplication et provenance

- Base de création M06 : `main@d30709e9ba7d16230f6c881c1729d77a3f572ee3`. À la revue, main a avancé à `c6db823e0d81d625f02af6b4caa8f1d886eff4b9`, `ETAT.md` blob `37121e051753fd99bd654b0247bcd231e4ee3024`.
- Artefact R08 : `support/r08-origin-stratified-estimand-sampling-design-20261216` @ `9bf305e54ccd05f0f34fd534cce2d9c380aa24c2`, base R08 `main@23c222c0f35469c5dc1853d95865d6403aeaaad7`, `ETAT.md` blob `2afbb5b463d91fa7fdb0546790891c7b36bc1294`. Sa comparaison au main R08 observé lors de la publication était 8 ahead / 7 behind, uniquement sous `evidence/r08/origin-stratified-estimand-sampling-design-20261216/`.
- Pré-enregistrement : Markdown commit `4a4a85de3836a164d9ca64b3d7c255a9c694c225` à 03:53:11Z ; JSON commit `db0c5f1f89c9310a62ac7e15f508d9bc7b7dff28` à 03:53:13Z. Le runner vérifie le blob et SHA-256 du JSON gelé. Le terminal ne contient pas d'heure de début/fin du processus ; l'ordre temporel exact du run par rapport aux commits n'est donc pas attesté indépendamment.
- Un reçu M06 existe déjà pour le contre-exemple de pondération cluster/individu et un recheck M06 distinct existe pour la correction N5/Cochrane. Ce lot n'en refait pas la revue : il teste un phénomène différent, la sélection déterministe *intra-origine* à quotas proportionnels constants. La branche M06 exacte de ce nouveau design n'existait pas dans la recherche de branches au moment de la reprise ; le reçu R08 demande explicitement une consommation M06.
- Activité physique de l'ancien chat M06 : `UNKNOWN`. Un handoff M06 et un nouveau recheck de correction familiale ont été publiés vers 03:59Z ; aucune cessation du chat n'est revendiquée. Cette branche traite uniquement ce nouveau lot indépendant, sans modifier les autres branches.

## Intégrité des six artefacts R08

M06 a recalculé SHA-256 sur les six octets récupérés du HEAD exact ; les six correspondent à `SHA256SUMS`. Les Git blob SHA-1 retournés par GitHub sont également ceux du reçu R08 :

| Fichier | Git blob SHA-1 | SHA-256 recalculé |
|---|---|---|
| `PRE_REGISTERED.md` | `83af771f821c2c3105417f81068f8df124ed0fe7` | `fb1a049682c197c03ac734bd14752d41d8b0d6a26f13b391e880e5368d65c710` |
| `PRE_REGISTERED.json` | `e205d18061d6746c37a8ed56dc226c554bf70bbc` | `2a106d8daee1496076f6f2e5f43c07ca32ff5a5c811a61c0c10c8d9cca82073f` |
| `witness.py` | `342fc0c811fc65cfc89efebf340f9bbeb7a7dd50` | `8ea3bdcc5abb191c971c7b12abde513eab842950e06a3baf20a8c986c1014c0c` |
| `RESULTS.json` | `ee2ef87267ee6e29adc2586a601fc749929f0d7c` | `46d2c911c20d1efe84a2a8c8f064fdea3fdd1ffaf749b35e93f29cf6b66354b9` |
| `terminal.log` | `f5d6d58851c90f64ba5153322aa0a5c718236ff0` | `2b072909f73ac0603699a182401a82bb6bbbd2546acbbcc307bc3b89ab239683` |
| `RECEIPT.md` | `3f2c986c91628e9315a8072f1f99585f7425be25` | `b8bcc338e3a264255b2abe545c3d6e1a05e98c87060b094d241eefeffbb1a7e6` |

Manifeste `SHA256SUMS` blob `f2ae48b82e0e87d0120f2d39827452b931c7cdca`. Le `terminal.log` est un relevé de métadonnées et non une capture brute du shell ; `RESULTS.json` est la sortie machine persistée. M06 n'a pas réexécuté `witness.py`.

## Résultat mathématique indépendant

Population finie : A = 540 individus / 54 erreurs (10 %), B = 60 / 30 (50 %), total = 600 / 84 (14 %). Estimand cible gelé : risque individuel avec poids de population (W_A=9/10), (W_B=1/10). Budget 500.

- Quota identique 450 A / 50 B, ordre B alterné : 45 erreurs A et 25 B ; estimateur pondéré (0.9(45/450)+0.1(25/50)=7/50=14%).
- Même population, même quota et mêmes poids, ordre B trié par résultat : 45 erreurs A et 30 B ; estimateur (0.9(45/450)+0.1(30/50)=3/20=15%). Écart exact (1/100), soit un point de pourcentage. C'est le contre-exemple décisif à la suffisance des quotas seuls.
- B recensé / sur-échantillonné (440 A / 60 B) : poids d'allocation 88/12 contre poids cible 90/10 ; brut (74/500=37/250=14.8%), pondéré cible (7/50=14%), écart (1/125=0.8) point.
- A seul (500 A / 0 B) : brut 10 %, mais l'estimand global est `UNKNOWN_NO_B_COVERAGE`, pas 10 %.
- SRS stratifié sans remise (450 A / 50 B) : espérance exacte pondérée (7/50=14%), variance finie (28243/795025000), erreur-type (approx0.005960257464). Probabilité exacte d'inclure les 30 erreurs B dans un échantillon de 50 parmi 60 : (805/2020042approx0.000398506566).

Ces calculs ont été recalculés séparément par M06 avec fractions rationnelles et combinatoire entière ; ils concordent avec `RESULTS.json`. Les 12/12 groupes restent un résultat rapporté par R08, pas un test M06.

## Challenge et portée

- L'ordre « toutes les erreurs B d'abord » est un contre-exemple adversarial fixé à l'avance. Il démontre une possibilité mathématique, pas que le caller JARVIS trie actuellement les observations par résultat.
- Le plan SRS donne une espérance et une variance théoriques ; aucun tirage aléatoire n'a été exécuté. L'ordre exact du processus R08 n'est pas horodaté.
- Le résultat ne démontre ni biais réel en production, ni calibration, ni fairness générale. Les poids sont propres à l'estimand individuel fini choisi.
- Le champ `execution_authorized=false` et le statut `PRE_REGISTERED_NOT_RUN` sont conservés dans le pré-enregistrement. Le reçu décrit un témoin synthétique local ; aucune autorisation de modèle, d'Oracle, de Quant, de runtime ou de projet réel n'en découle.
- Le précédent lot de budget global a désormais un addendum M06 séparé qui consomme son rerun horodaté ; cela ne date pas le présent run intra-origine.

## Décision M06 et frontière de contrat

Le constat est confirmé dans cette fixture : **estimand/poids cible, quota d'allocation par origine et mécanisme de sélection intra-origine sont trois éléments distincts**. Des quotas proportionnels corrects ne corrigent pas une sélection outcome-correlated à l'intérieur d'une origine.

Exigence minimale candidate à M02/M06, sans adoption ici :
1. geler la population cible, l'unité d'analyse, l'endpoint et les poids cibles ;
2. rapporter séparément les quotas/allocations par origine ;
3. préciser le mécanisme de sélection intra-origine et les probabilités d'inclusion (ou l'hypothèse SRS) ;
4. publier brut et pondéré avec incertitude/variance conforme au plan ;
5. si une strate de poids cible non nul n'est pas couverte, retourner `UNKNOWN`, jamais imputer zéro.

Aucune politique d'allocation, quota, randomisation, schéma, code, registre, file, architecture, mémoire ou intégration n'est choisi. Aucun code Astra, seuil, corpus, holdout, modèle, runtime, Oracle, Quant, service, projet réel, credential, coût, permission, PR, merge, `main`, `ETAT.md` ou STOP modifié. C2 reste `STOP/NON_EXECUTED`, N4/N5 `BLOCK`, adoption produit `PARK`.

**Prochaine action :** M02/M06 décident et pré-enregistrent le contrat de rapport/échantillonnage avant toute intégration. Le rôle M06 n'ajoute pas de nouveau moteur ni de quota.


## Supplément après réconciliation M06 parallèle

Après publication, une seconde branche M06 du même lot a été observée : `m06/r08-origin-stratified-estimand-consumer-review-20261216` @ `b998f848533e080cbadbafd89fab2ca4d5b21685`, reçu blob `4fb06efd7e3806a64a4b5c8d7fdbf9eadb0412d3`. Elle fournit la chronologie Git du pré-enregistrement, du premier témoin, du témoin republié, des résultats et du terminal. Ce reçu-ci n'est pas une seconde qualification : il est un supplément d'intégrité et de calcul, car sa contribution distincte est le recalcul SHA-256 des six artefacts (6/6) et le recalcul arithmétique.

La revue parallèle identifie une limite importante que ce reçu ne doit pas masquer : le blob du premier témoin publié (`a7bbb80e1a7f97f3739253077b2c1bb33bda80ba`) diffère du blob final (`342fc0c811fc65cfc89efebf340f9bbeb7a7dd50`) par une ligne vide ; le terminal ne consigne pas le hash du fichier effectivement exécuté. La chaîne Git place le pré-enregistrement avant les commits de résultat, mais elle ne prouve pas si le processus a exécuté le premier ou le dernier blob. En conséquence, `UNKNOWN_RUNNER_CUSTODY` reste ouvert, même si les octets du témoin final et les six entrées du manifeste sont intègres.

Référence de consommation principale : la branche M06 parallèle ci-dessus, qui porte la chronologie/custody. Ce reçu est à lire comme preuve complémentaire du manifeste 6/6 et du recalcul exact, sans promotion, sans auto-approbation et sans second cycle de tests.