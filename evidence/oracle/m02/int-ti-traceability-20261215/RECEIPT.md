# M02 — revue de traçabilité M02-INT01–08 vers TI01–08

Date : 2026-12-15  
Statut : `PASS_SCOPE_M02_INT_TI_TRACEABILITY_REVIEW` ; couverture documentaire améliorée, aucune campagne exécutée.  
HEAD observé avant correction : `8a8015f75c959ba7f7eebf6a916d1c346c09cae1`.

## Sources internes épinglées

- `docs/oracle/m02/02_BESOINS.md`, blob `2fc4a35ce451dc95433289043df7932acb2cdc74`.
- `docs/oracle/m02/03_SFD.md`, blob `1cadef94e86a5cd04505f11bfc88dbaf8e52b72f`.
- `docs/oracle/m02/04_STRATEGIE_TESTS.md`, avant correction blob `6783f2f86a12ee62335c97a5ebe22ee8522d4058`.

## Revue de couverture

| Besoin | Test | Revue |
|---|---|---|
| INT01 — objectif, contraintes, faits/hypothèses, bénéficiaires et parties prenantes | TI01 | Ajout explicite des bénéficiaires et parties prenantes autorisées. |
| INT02 — méthodes adaptées et budget borné | TI02 | Le coût de routage, d'estimation de difficulté et des vérificateurs est inclus dans le budget total. |
| INT03 — alternatives, coût d'opportunité, risques, pré-mortem, conséquences aval, valeur de l'information, suffisance | TI03 | Ajout explicite du pré-mortem, des conséquences aval, de la valeur de l'information et du seuil de suffisance. |
| INT04 — correction externe, preuves primaires, données périmées, injection et contrôle des effets | TI04 | Ajout explicite de la donnée/source périmée ou invalidée, en plus de la fausse preuve, de l'injection et du reward hacking. |
| INT05 — incertitude, abstention/refus/escalade, surconfiance et abstention excessive | TI05 | Distinction ajoutée entre refus correct et mission nominale non accomplie ; escalade et abstention rendues explicites. |
| INT06 — A–F, contexte, caches, mémoire et comparaison à budget égal/croissant | TI06 | Comparaison explicite des mécanismes de contexte, caches et mémoire, à budget égal puis budgets croissants admis. |
| INT07 — référentiel versionné, niveau par domaine/scope, final aveugle et références indépendantes | TI07 | Verdicts par domaine/scope explicités ; aucun niveau global ni score compensatoire. |
| INT08 — valeur utile, coût humain total, rework et autonomie sûre | TI08 | Couverture déjà explicite ; `NO_CHANGE_REQUIRED`. |

## Correction documentaire minimale

Commit : `4946f8b36f0e70da9a375ca0c64e8b88f91b3ee7`  
Nouveau blob de `docs/oracle/m02/04_STRATEGIE_TESTS.md` : `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`.

Seules les descriptions de TI01, TI03, TI04, TI05, TI06 et TI07 ont été précisées. Aucun seuil, corpus, résultat historique, critère Q01–Q05, C2, droit, permission, ressource ou admission n'a été modifié. Le statut C2 a été repris uniquement de la ligne M02 existante d'ETAT pour préserver les limites ; aucun artefact, code, reçu ni exécution C2 n'a été inspecté. Le lot masqué n'a pas été consulté.

## Vérification et limites

- Relecture GitHub après écriture : le blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0` contient les six descriptions mises à jour.
- Test réellement exécuté : revue statique de traçabilité entre les exigences M02-INT01–08 et les cas TI01–08 ; aucun test automatisé, modèle, benchmark, runtime ou service Oracle lancé.
- `UNKNOWN` : la qualité réelle des oracles, la puissance statistique et la performance des modèles ne sont pas démontrées par cette revue.
- Décision : `PASS_SCOPE_M02_INT_TI_TRACEABILITY_REVIEW`, correction documentaire minimale, aucun changement de seuil ni promotion.
