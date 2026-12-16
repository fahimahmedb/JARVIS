# M02 — contre-épreuve équilibrée de l'estimand CPU

Date : 2026-12-16. Evidence-only, aucun changement de code, de seuil ou de protocole.
Statut : `PASS_SCOPE_BALANCED_FAMILY_COUNTEREXAMPLE` ; `FINDING_CPU_ESTIMAND_AMBIGUITY_PERSISTS_UNDER_STRATIFICATION` ; `PARK_PROTOCOL_CHANGE_PENDING_PR5_REVIEW`.
C2 STOP / NON_EXECUTED ; qualification effective UNKNOWN.

## Sujet et périmètre exact

- Base de publication : `main` @ `9b11db30c6cdfad5f8019d34d11f77419d1a3be0`.
- Contrat M02 actuellement sur main : `docs/oracle/m02/04_STRATEGIE_TESTS.md`, blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`. Il prévoit CPU-s et bootstrap stratifié par famille pour les métriques continues, mais ne fixe pas d'estimand CPU primaire.
- Proposition prospective examinée, non intégrée à main : PR #5 OPEN/DRAFT, HEAD `bff2ee0cd8ada57276f949162111e1b838d908d3`; `docs/oracle/M02_INTELLIGENCE_CAMPAGNE.md`, blob `4ae4234fcc89dfae7b25ed1ebfc33a3e98b25f10`. Sa voie B0 propose une réduction CPU-s >= 15 % avec borne basse du gain d'efficacité > 0.
- Contre-épreuve antérieure réutilisée sans rejeu : branche `m02/ti-utility-tradeoff-review-20261216` @ `6be8be341ab9f267fa736d6dbcc095501f44b289`, `CPU_AGGREGATION_ADDENDUM.md` blob `8bf6970747c47f2a8db1ad757dd5cf0dd43d298a`. Le présent lot vérifie une autre propriété : l'inversion persiste-t-elle avec un plan équilibré entre les six familles prévues ?

## Test synthétique exécuté

Environnement : CPython 3.13.5, scratch local, calcul déterministe, aucun réseau.

Plan : six familles ; douze missions par famille ; onze paires courtes `(CPU référence=10, candidat=5)` et une paire longue `(1000, 1200)` dans chaque famille. Cela respecte l'équilibre 6 × 12 de la proposition N4/N5, mais les coûts et résultats sont entièrement fabriqués.

Estimands :
- moyenne des réductions relatives par mission : `mean(1 - candidat_i / référence_i)` ;
- réduction du coût total : `1 - sum(candidat_i) / sum(référence_i)`.

Bootstrap diagnostique : 10 000 réplications, rééchantillonnage avec remise de 12 missions dans chacune des six familles, graine fixe `20261216`, intervalles percentile 2,5–97,5 %. Ces intervalles sont un diagnostic synthétique, pas une borne confirmatoire ni une inférence sur une charge réelle.

Script exécuté :

```python
import random
import statistics

families = [[(10, 5)] * 11 + [(1000, 1200)] for _ in range(6)]
pairs = [pair for family in families for pair in family]
macro = statistics.mean(1 - c / b for b, c in pairs)
pooled = 1 - sum(c for b, c in pairs) / sum(b for b, c in pairs)

rng = random.Random(20261216)
macro_boot, pooled_boot = [], []
for _ in range(10_000):
    draw = [pair for family in families
            for pair in rng.choices(family, k=len(family))]
    macro_boot.append(statistics.mean(1 - c / b for b, c in draw))
    pooled_boot.append(
        1 - sum(c for b, c in draw) / sum(b for b, c in draw)
    )

macro_boot.sort()
pooled_boot.sort()
print("n", len(pairs), "families", len(families), "per_family", 12)
print("totals", sum(b for b, c in pairs), sum(c for b, c in pairs))
print("macro_pct", 100 * macro)
print("pooled_pct", 100 * pooled)
print("family_macro_pct", [
    100 * statistics.mean(1 - c / b for b, c in family)
    for family in families
])
print("family_pooled_pct", [
    100 * (1 - sum(c for b, c in family) / sum(b for b, c in family))
    for family in families
])
print("macro_ci_pct", 100 * macro_boot[249], 100 * macro_boot[9749])
print("pooled_ci_pct", 100 * pooled_boot[249], 100 * pooled_boot[9749])
```

Sortie observée :

```text
n 72 families 6 per_family 12
totals 6660 7530
macro_pct 44.166666666666664
pooled_pct -13.06306306306306
family_macro_pct [44.166666666666664, 44.166666666666664, 44.166666666666664, 44.166666666666664, 44.166666666666664, 44.166666666666664]
family_pooled_pct [-13.06306306306306, -13.06306306306306, -13.06306306306306, -13.06306306306306, -13.06306306306306, -13.06306306306306]
macro_ci_pct 39.30555555555555 48.05555555555556
pooled_ci_pct -16.32213622291022 -1.85185185185186
```

Assertions numériques observées : les six familles ont chacune le même gain macro positif et le même gain pooled négatif ; l'intervalle bootstrap macro reste positif et l'intervalle pooled reste négatif.

## Challenge et interprétation

- Le désaccord ne dépend pas d'une répartition inégale du nombre de missions entre familles : le plan 6 × 12 est équilibré.
- Le bootstrap stratifié par famille ne choisit pas l'estimand. Les deux intervalles répondent à deux questions différentes et inversent la décision dans ce témoin synthétique.
- Pour une revendication de capacité totale économisée, le ratio des sommes est l'estimand naturel ; pour une revendication de gain relatif moyen par mission, la moyenne des ratios est pertinente. Le choix dépend de la finalité et de la pondération déclarée ; aucune préférence OWNER n'est inférée.
- Le présent témoin ne prouve ni performance réelle, ni validité d'une marge, ni non-régression métier. Il ne justifie aucun changement rétroactif ou automatique de seuil.

## Décision

Conserver le finding : avant tout gel QA de PR #5, définir l'estimand primaire, les poids des familles, la règle des dénominateurs nuls et la présentation séparée des deux métriques. Ne pas substituer l'une à l'autre. Tant que le protocole n'est pas décidé, le verdict d'efficacité concerné reste UNKNOWN.

Portée : contre-épreuve synthétique uniquement. Aucun modèle, Hermes, Qwen, corpus réel, oracle, holdout, runtime, Oracle, Quant, C2 ou lot masqué consulté/exécuté. Aucun accès, permission, service, seuil, activation, promotion, dépense ou ETAT.md modifié. PR #5 reste OPEN/DRAFT. Aucune revue indépendante formelle n'est revendiquée ; ce reçu est un challenge M02, pas un APPROVE de PR #5.
