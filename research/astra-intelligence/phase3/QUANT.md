# F03/F04/F06 · Chronologie et réplication

**Plan figé, uniquement séries synthétiques.** Pas de données financières réelles, de conseil, d’effet externe ou d’accès à un autre projet. Réemploi de `science.temporal`, `evaluation.holm` et `science.replication` de phase II. Les résultats restent publics, DEV et sans valeur de qualification.

Deux générateurs à graines 731 et 732. Chacun fournit 48 périodes de développement, puis 32 périodes de contrôle stable et 32 après rupture. Une famille par période. Chaque période contient deux observations de même origine, sans indépendance supposée entre elles. Le signe disponible avant décision est de probabilité 1/2. Le résultat brut vaut trois unités dans le sens du signe plus un bruit entier uniforme de −2 à 2. Après rupture, inverser le sens économique sans modifier le signe disponible. Coûts décidés avant l’observation des résultats de contrôle, une unité de frais et une de glissement pour une décision non nulle. Pas de valeur temps imputée au signal. L’horloge et l’univers sont artificiels.

- H1, la règle de même signe dépasse la décision nulle en valeur nette dans les deux régimes. H2, l’inversion de régime détruit cet avantage. L’effet est le cumul par famille avant comparaison. Ne pas remplacer le candidat perdant après observation.
- Comparateurs fixés, décision nulle, même signe, signe opposé et signe placebo alterné entre les deux observations de chaque famille. Sélection sur développement seulement par somme nette, départage lexical. Tous les résultats restent enregistrés.
- Si l’indépendance des parents est attestée, diagnostics binomiaux exacts unilatéraux des trois règles non nulles contre zéro sur les deux fenêtres des deux graines, égalités exclues. Holm sur la famille entière des 12 diagnostics. L’interprétation du test porte sur la probabilité d’un signe favorable parmi les non-égalités. Une valeur moyenne positive n’est pas sa conséquence. Sans indépendance, calcul descriptif seul.
- Contre-épreuves obligatoires, période manquante, observation doublée, valeur publiée après décision, coûts altérés, plan changé, labels chevauchants, résultat issu de la même équipe présenté comme réplication. Une série générée avec une autre graine par le même auteur et programme ne constitue pas une validation externe.

## Résultats

[Plan d’origine](https://github.com/fahimahmedb/JARVIS/commit/824d3cc2f3fc273dd76abf4492f3cc525d73735e), [banc](chronology_trial.py), [résultats intégraux](evidence/chronology.json) par `python3 -I -B chronology_trial.py`. Deux tirages indépendants simulés du **même générateur**, avec une inversion programmée de l’effet. Unités nettes synthétiques par fenêtre. Chacune comporte 64 observations mais seulement 32 parents.

| Graine | Règle figée | Développement | Stable | Rupture |
|---|---|---:|---:|---:|
| 731 | Même signe | 116 | 57 | −308 |
| 731 | Signe opposé | −500 | −313 | 52 |
| 731 | Placebo | −162 | −51 | −164 |
| 732 | Même signe | 95 | 61 | −320 |
| 732 | Signe opposé | −479 | −317 | 64 |
| 732 | Placebo | −179 | −107 | −124 |

Le témoin sans décision est à zéro partout. H1 réfutée dans ces deux séries. H2 est compatible avec le mécanisme de génération connu. **Aucune découverte empirique.** Remplacer après coup la règle par le signe opposé confondrait sélection et validation. Les 12 diagnostics bruts et corrigés sont conservés sans agrégation de leurs p-values. La seconde graine ne fournit pas de source, de code ou de vérificateur indépendant. N5 demeure UNKNOWN.

[Quatre tests](evidence/chronology.log) par `python3 -I -B check.py test_chronology`. Périodes absentes, parents substitués, dérives de coûts, publication future, chevauchement temporel et empreintes incohérentes refusés. Le re-hachage ne répare pas une date interdite. Médiane 7,87 ms par évaluation du panneau complet sur 12 appels, hors production des données. Dans ce banc les empreintes des données sont calculées sur les tirages générés, sans dépositaire externe. Le contrôle de version nécessite des empreintes gelées indépendamment en usage réel.

Raccord [chronology.challenge](astra3/chronology.py), titulaire M06 avec M04/M02, R08 consommateur possible de la démonstration méthodologique. Le contrat concerne uniquement les deux jeux de ce protocole. Pour une autre étude conserver le calcul de phase II, redéfinir avec le dépositaire le calendrier, le domaine, la famille d’hypothèses et le statut des groupes dépendants avant observation. Ne pas appliquer ce générateur à un projet effectif. Repli par retrait du banc. Appui S33–34 et [Harvey, Liu et Zhu](https://people.duke.edu/`charvey/Research/Published_Papers/P118_and_the_cross.PDF) sur la sélection multiple en recherche quantitative. Les hypothèses ne bénéficient d’aucune preuve d’originalité ni d’utilité extérieure.
