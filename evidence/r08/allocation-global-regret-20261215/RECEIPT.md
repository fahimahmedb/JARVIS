# R08 — Astra III allocation : minimax-regret global

15 décembre 2026  
Verdict : PASS_SCOPE_R08_ALLOCATION_GLOBAL_REGRET_CORRECTION_DEV_ONLY  
Adoption : PARK — revue indépendante M03 requise ; candidat non intégré.

## Origine

M03 a réfuté le premier candidat R08 dans #7739280880 : le minimax-regret était calculé uniquement parmi les leaders maximin. Une action non-maximin peut pourtant minimiser le regret sur l'ensemble des actions terminales faisables.

## Sources primaires

Snapshot Astra III : 44661d5efa3892cd41492a4eeab87c9da9242ea4.

- allocation.py : blob 5795b50a376c60c7147ca0478fb3d7b0c7f659f7
- strategy.py : blob 37b5a6e3e5b631ede7cb9b7160a07f8571165e9e
- information.py : blob 1427f314f6e9a252d89c5e34ab61c243d893ce49
- reasoning.py : blob 01077c32daca298831cd6ad26a8d795e6fe630c6
- test_allocation.py : blob 50952da5eab9b9df7661f2a16df5c328e89a5952

Le témoin vérifie aussi les blobs exacts des fragments exécutés : require/natural/label, frontier/alternatives, fits et advise.

## Contre-exemple

A=(5,10,5), B=(5,5,10), C=(4,8,8), trois mondes. Oracle indépendant : maximin {A,B}, minimax-regret global {C} (regrets 5, 5, 2).

- Source : choisit arbitrairement A.
- Premier candidat R08 : {A,B} pour les deux critères — faux pour minimax-regret.
- Candidat corrigé : {A,B} en maximin, {C} en minimax-regret, sans arbitrage automatique.

## Diff minimal

Dans last(), remplacer le classement limité aux leaders par le classement sur toutes les actions faisables :

~~~diff
- leaders = tuple(acts[i] for kind,i in base["optima"] if kind == "direct")
- undominated = alternatives(dict(zip(leaders, matrix(leaders,ws))))["maximin"]
- choice = (base["guarantee"], "finish", undominated[0])
+ ranking = alternatives(dict(zip(acts, matrix(acts,ws))))
+ choice = ((base["guarantee"], "finish", ranking["maximin"][0])
+           if len(ranking["maximin"]) == 1 else
+           (base["guarantee"], "preference",
+            {"maximin": ranking["maximin"], "minimax_regret": ranking["minimax_regret"]}))
~~~

Le patch ne touche qu'au classement terminal. STOP, budgets, probes et execution_authorized=False restent inchangés.

## Vérification réellement exécutée

CPython 3.13.5 :
- 10/10 tests internes PASS, dont 4 régressions d'allocation reconstituées depuis le test source épinglé.
- 5/5 tests du fichier test_allocation_global_regret.py PASS.
- 20 412 matrices exhaustives (2–3 actions, 3 mondes, utilités 0–2) : premier candidat = 90 divergences ; candidat corrigé = 0.
- Contre-exemple reproduit à une feuille imbriquée ; renommage de labels et STOP préservés.
- git apply --check et git apply PASS sur le blob source exact ; blob candidat résultant faa092d22b98846f27d38607e6c60fe5ed55c9f6.
- Le témoin est archivé dans witness.part01…witness.part06 ; reconstruct_witness.py le reconstitue. terminal.log et SHA256SUMS sont fournis.

## Décision et limites

PASS_SCOPE en DEV seulement. PARK jusqu'à revue M03 et intégration par le propriétaire. R08 ne s'auto-approuve pas. Données synthétiques, aucun modèle probabiliste, aucun gain réel revendiqué. Aucun code produit, main, ETAT, PR23, runtime, modèle, Oracle, Quant, projet réel, permission, coût ou activation modifié.


## Reconciliation with prior allocation tie-preference evidence (15 Dec 2026)

The earlier branch `support/r08-allocation-tie-preference-20261215` also challenges the same `astra3/allocation.py` terminal selector, but with a different counterexample: label-dependent selection among maximin ties. This branch addresses the separate defect where minimax-regret was computed only among maximin leaders rather than all feasible terminal actions. These are **complementary candidates for one allocation consumer**, not separate integration projects. M03 should review the two contracts together; adoption remains PARK and no candidate is integrated by R08.
