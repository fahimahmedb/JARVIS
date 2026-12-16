# M06 — addendum consommateur R08 : correction identité familiale et références cluster (16 décembre 2026)

**Disposition :** `PASS_SCOPE_M06_BIBLIOGRAPHIC_CORRECTION` / `CLOSED_COCHRANE_BIBLIOGRAPHIC_METADATA_MISMATCH` / `FINDING_N5_PRE_REGISTRATION_RUNNER_MISMATCH_REMAINS` / `UNKNOWN_CORRECTED_N3_NAMESPACE_PERFORMANCE_AND_REAL_IDENTITY_CUSTODY` / `BLOCK_CONSUMER_STATUS_FIRST_INTEGRATION` / `PARK_CONTRACT_ADOPTION_AND_PROMOTION`.

## Identité et non-rejeu

- Correction R08 evidence-only : branche `support/r08-family-identity-evidence-correction-20261216`, HEAD `37e56963fc8f81476484b31af4bc5d58085cc25c`, reçu blob `4d5ab78a13688e88ed4d0afa607d1551ecadbd41`, base exacte `main@23c222c0f35469c5dc1853d95865d6403aeaaad7`.
- Les trois commits de correction ne changent que `evidence/r08/family-identity-evidence-correction-20261216/RECEIPT.md` : `142db0cdd187da4e83da534f4cf22d9a0586ba4e` (N5 et métadonnées), `8dc057759fb78e6694b12bb76553772e0d69fc31` (frontière d'indépendance), `37e56963fc8f81476484b31af4bc5d58085cc25c` (identité reviewer).
- Revue M06 antérieure : branche `m06/r08-independence-family-estimand-consumer-review-20261216`, commit `ec11785add706e860b52c0558cc22782072f14c0`, reçu blob `70d7ae38ab24f307cb63701a07681fe9b1005fbe`.
- Source R08 du finding N5 : branche `support/r08-family-identity-normalization-challenge-20261216` @ `fffe154dfeac8383e2f82cf1f6aea53679961520`, pré-enregistrement blob `3c1eeeddaff6f745bfe8d92f895bdcf3e0ce4d47`, runner blob `a404cfec44a17f29ac5d61eeca6e2fcecdd86a5f`.
- Aucun test R08 rejoué ; aucune source, branche R08, seuil, pré-enregistrement, code produit, main, ETAT, permission ou STOP modifié dans ce lot.

## Correction bibliographique vérifiée

Sources primaires consultées :
- Cochrane, [Chapter 23: Including variants on randomized trials](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-23) : la citation officielle donne Higgins JP, Eldridge S, Li T, chapitre mis à jour en octobre 2019, dans le *Cochrane Handbook for Systematic Reviews of Interventions*, version 6.5, Cochrane 2024. Les sections 23.1.1–23.1.3 précisent que le groupe est l'unité d'allocation dans un essai randomisé en grappes, que les réponses intra-grappe peuvent être corrélées, et qu'ignorer cette structure produit des intervalles de confiance trop étroits et des valeurs P trop petites.
- McKenzie et al., [BMJ 2025;388:e080472](https://www.bmj.com/content/388/bmj-2024-080472) : publication du 6 janvier 2025, extension CONSORT de reporting pour les essais randomisés croisés en grappes (CRXO).
- Kahan et al., [BMJ 2026;393:e089050](https://www.bmj.com/content/393/bmj-2025-089050) : publication du 21 mai 2026, cadre CRT-Estimands, extension de l'ICH E9(R1) pour les essais randomisés en grappes.

La correction R08 est exacte sur ces métadonnées. Le finding M06 antérieur `FINDING_R08_COCHRANE_CITATION_METADATA_MISMATCH` est **CLOSED**. Ces références soutiennent des principes pour les essais randomisés en grappes ; elles ne prouvent pas que les données JARVIS sont clusterisées et ne créent pas un contrat statistique universel pour JARVIS.

## Finding N5 conservé

- Le pré-enregistrement R08 définit N5 comme N3 appliqué au couple `(registry_namespace, label)`. N3 = `strip + NFKC + casefold`.
- Le runner exact, fonction `key()`, lignes 25–28, applique à la place `norm(value, "N4" if method == "N5" else method)`, puis ajoute le namespace. N4 supprime également U+200B.
- Le score publié N5 `(2 faux négatifs, 1 faux positif)` décrit donc N4+namespace, pas la méthode pré-enregistrée N3+namespace. Le `6/6` est un PASS de la matrice effectivement codée, pas une conformité au pré-enregistrement.
- Le spot-check M06 antérieur N3+namespace `(3 FN, 1 FP)` n'a pas été reproduit dans cette consommation. Les commits et commentaires consultés proviennent du même principal GitHub connecté ; ce résultat reste rapporté par M06, pas une mesure vérifiée par une identité indépendante. La performance corrigée reste **UNKNOWN** ; ne pas revendiquer que « aucune méthode ne passe » comme résultat indépendant.
- Ne pas réécrire rétroactivement le pré-enregistrement ni les reçus historiques. Toute nouvelle matrice doit être pré-enregistrée avant exécution et lier son runner exact au terminal/résultat.

## Séparation des axes et autorité

1. `origin_id` : identité d'origine, unité d'échantillonnage/allocation/dépendance seulement si provenance, namespace et custody de confiance sont établis.
2. `family_ref` : famille de transfert/généralisation ; l'unicité de famille ne prouve pas l'indépendance statistique.
3. `estimand` : population cible, endpoint, résumé, pondération individu/tâche versus origine/cluster, marginal versus cluster-spécifique.

Ces trois axes ne sont pas interchangeables. Le consommateur doit traiter `status=VETO` avant tout nombre ; supprimer P côté producteur est une défense en profondeur, pas un remplacement du contrôle status-first.

M02 conserve l'autorité sur le contrat statistique et le consommateur status-first ; M03/M04 conservent l'autorité sur identité/provenance ; M06 conserve la revue consommatrice ; R08 ne s'auto-approuve pas et ne promeut pas. Aucune review formelle par une identité GitHub distincte n'est démontrée.

## Décision

- `CLOSED_COCHRANE_BIBLIOGRAPHIC_METADATA_MISMATCH`.
- `FINDING_N5_PRE_REGISTRATION_RUNNER_MISMATCH_REMAINS`.
- `UNKNOWN_CORRECTED_N3_NAMESPACE_PERFORMANCE_AND_REAL_IDENTITY_CUSTODY`.
- `BLOCK_CONSUMER_STATUS_FIRST_INTEGRATION` / `PARK_CONTRACT_ADOPTION_SOURCE_INTEGRATION_AND_PROMOTION` jusqu'au contrat gelé M02/M03 et à une revue réellement distincte.
- C2 reste `STOP/NON_EXECUTED` ; N4/N5 restent `BLOCK`. Aucun corpus réel/masqué, modèle, runtime, Oracle, Quant, projet réel, credential, service, permission, coût ou activation touché.
