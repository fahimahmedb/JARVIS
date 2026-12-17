# Répondre sur une date passée sans laisser un test postérieur changer l’avis

**Résultat du banc :** avec un index vérifié à 18 h et une question portant sur 14 h, Jarvis peut retrouver le constat applicable à 14 h. Le lecteur précédent refusait l’index entier dès qu’il contenait aussi un résultat postérieur. Le nouveau mode écourte la recherche à la date demandée, sans ouvrir la pièce ultérieure et sans modifier le mode strict déjà vérifié.

| Cas fictif | Réponse concernant la date demandée | Pièces lues |
|---|---|---:|
| Test positif avant 14 h, échec après | Critère daté attesté ; aucune décision sur l’état actuel | 1 |
| Échec avant 14 h, test positif après | L’échec reste attesté à la date demandée | 1 |
| Seuls des résultats postérieurs sont proposés | Pas de preuve pour la date | 0 |
| Deux résultats contradictoires sont déjà admissibles avant ou à la date | Abstention, budget insuffisant pour les rapprocher | 0 |
| Résultat de la bonne version exactement à 14 h, ou résultat concurrent d’une autre version | Même réponse que le lecteur antérieur pour la bonne version | 1 par cas |

Le dossier d’admission doit fournir **une empreinte préalablement vérifiée de l’index et sa date d’observation** ; un résultat prétendument daté après cet index est incohérent et est refusé. Version, environnement, intégrité de la pièce et droit courant restent vérifiés. Ce que l’on peut **établir aujourd’hui sur un événement antérieur** ne dit pas ce que l’équipe **savait à l’époque**, ni si le service est disponible aujourd’hui. Aucune action actuelle ni aucun déploiement n’est autorisé par le résultat. Ce mode ne reconstitue pas ce qui aurait dû être fait.

[Six cas gelés et reçu](evidence/r08-retrospective-read.synthetic.json) · [Blobs et empreinte de gel](evidence/r08-retrospective-read-pins.json). Python 3.12.16 : `python3 -BS -m unittest -v dev.m04.test_retrospective_read dev.m04.test_decision_read_scope` (**7 nouveaux + 6 d’origine réussis**). Deux constats datés utilisables au lieu d’un refus de format, dans deux cas construits ; pas de réduction du nombre total de lectures revendiquée, même budget maximal d’une pièce. Aucun modèle, source réelle, exécution de résultat, nouveau droit ni modification de l’essai sur iPhone.

Cadre M04 du 17 décembre à 18 h 05. Réutilisation éventuelle par un consommateur disposant déjà de cette provenance d’index. Ce lot est une régression d’auteur, **pas** un gain Astra ni une nouvelle validation indépendante M06. Le [premier cas R08](R08-SCOPED-READ.md) garde sa portée et son résultat propres.
