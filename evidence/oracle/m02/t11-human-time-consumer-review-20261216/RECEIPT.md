# M02 — revue consommateur du contrat de mesure du coût humain M03-T11

Date : 2026-12-16. Evidence-only, revue de conception et calcul arithmétique indépendant.
Verdict : `PASS_SCOPE_M02_T11_CONSUMER_REVIEW` / `PASS_SCOPE_PERSON_TIME_INTERVAL_UNION_ARITHMETIC` / `FINDING_INTERVAL_COMPLETENESS_IS_DECLARATIVE` / `UNKNOWN_REAL_HUMAN_EFFORT_PROVENANCE` / `PARK_T11_PRODUCT_QUALIFICATION`.

## Identités exactes

- Main au départ : `528c6ca1be91f5f0eca3da1a8bba093647d27aad`.
- `ETAT.md` à ce HEAD : blob `c8655792d16af2b4afabbf0d677f7194a02fef3c`.
- Stratégie M02 `docs/oracle/m02/04_STRATEGIE_TESTS.md` : blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`, inchangé au HEAD courant.
- Reçu producteur M03-T11 : commit `461557c6e609a067480b01bae1720b6128f53a4b`, `RECEIPT.md` blob `0f946f9ba0884f560c40f5fd6a677adbfc2e5dee`.
- Proposition de campagne M02 PR #5 : HEAD `bff2ee0cd8ada57276f949162111e1b838d908d3`, OPEN/DRAFT ; considérée comme proposition, non comme canon intégré.

## Question de consommation

M02 INT04/TI08 demande de mesurer la valeur finale, le temps humain total, les interventions, les corrections/rework et la reprise. La proposition PR #5 distingue aussi les minutes humaines totales du wall-time p50/p95. Le reçu M03-T11 fournit un candidat concret de calcul par union d'intervalles, mais son périmètre et ses limites doivent être conservés.

## Constat vérifié

1. **Sémantique du temps humain.** Le reçu M03-T11 fusionne les intervalles qui se chevauchent pour chaque acteur, puis additionne les durées-union entre acteurs. Pour OWNER [0,60] et [30,90], l'union vaut 90 s ; pour REVIEWER [30,90], elle vaut 60 s. Le temps-personne total vaut donc 150 s. La somme naïve des trois intervalles vaut 180 s et la durée écoulée globale vaut 90 s : ces deux nombres répondent à d'autres questions.
2. **Recalcul indépendant.** Les trois valeurs (150 s de temps-personne, 90 s écoulées, 180 s de somme brute) ont été recalculées localement. Le calcul n'utilise que les intervalles synthétiques publiés dans le reçu ; aucune durée réelle n'est mesurée.
3. **Complétude matériellement déterminante.** Le témoin M03 compare D=(100 CPU s, 360 s humains), F=(140,480) et A=(80,660), où A comprend 420 s de correction tardive. Avec ces données complètes, la frontière annoncée est A,D. Si les 420 s sont omises, A=(80,240) domine D et F et devient seul sur la frontière. Le recalcul indépendant de dominance confirme que l'omission peut inverser la décision.
4. **Limites du producteur.** Le reçu M03 précise que les secondes sont injectées, non mesurées sur le produit ou sur un OWNER réel ; la complétude est déclarative ; aucun test distinct d'échéance manquée n'a été exécuté. Un appelant qui omet ou sous-déclare une correction peut donc fausser le résultat malgré une arithmétique correcte.

## Décision M02

- L'union des intervalles par acteur est une définition cohérente du **temps-personne actif** lorsque les intervalles, l'identité des acteurs et leur complétude sont fiables. Additionner les unions entre acteurs évite le double comptage intra-personne tout en conservant le travail concurrent de personnes différentes.
- Le **temps écoulé** doit rester une mesure distincte (début-fin de mission / wall-time) ; il ne remplace pas le temps-personne. Le protocole M02 ne doit pas confondre effort humain et latence.
- Pour toute future campagne TI08 admise, la provenance des intervalles et leur complétude doivent être attestées par une source traçable, pas par un simple booléen déclaré par le candidat. Une observation incomplète, une catégorie absente ou une correction tardive non réconciliée impose UNKNOWN. Le test d'échéance manquée reste à faire dans le périmètre du producteur.
- Aucun changement des seuils, du corpus, des critères historiques, de C2 ou du contrat M02 n'est justifié par ce témoin synthétique. Le reçu M03-T11 n'est pas une qualification produit ni une mesure réelle. PR #5 reste DRAFT et n'est pas approuvée par cette revue consommateur.

## Limites et non-actions

Aucun modèle, Hermes, Qwen, benchmark, runtime, réseau, Oracle, Quant, projet réel, corpus final, holdout, permission, service, coût, activation, merge ou intégration exécuté/modifié. C2 reste STOP / NON_EXECUTED ; aucun lot masqué ou refusé consulté, rejoué ou modifié. Aucun test M03-T11 rejoué ; seul le calcul arithmétique sur les valeurs du reçu a été recalculé. Aucun changement de `main` ou `ETAT.md`. Cette revue n'est ni un APPROVE GitHub ni une revue indépendante formelle de PR #5 ou du producteur M03.
