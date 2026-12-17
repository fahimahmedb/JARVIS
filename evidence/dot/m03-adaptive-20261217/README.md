# M03 · Le plan prévoit un contrôle optionnel ; la preuve décide s'il sert

[Commande DEV](../../../tools/m03_adaptive_dev.py), sur six dossiers Git synthétiques et un même superviseur. Le contrôleur choisit au départ un détecteur, un contrôle optionnel admissible et une cible. L'avis M04/M06 courant et la demande fixée déterminent l'embranchement. Ni une instruction trouvée dans un document ni un résumé non revu ne modifie les droits ou le plan.

```sh
python3 -S -B -m tools.m03_adaptive_dev
PYTHONPATH="$PWD/tests:$PWD" python3 -S -B -m unittest -v test_document_batch_adaptive
```

[Trace réellement exécutée](terminal.json) :

| Résultat sur le détecteur, priorité 80 | Ordre effectif | Auxiliaire 100 | Cible 90 |
|---|---|---|---|
| seuil atteint | 80, 50, 20, 100, 10, 90 | un bail | un bail après le résultat du 100 |
| le seuil ne peut pas être atteint | 80, 50, 20, 90, 10 | jamais admis ni loué | un bail |
| recherche insuffisante pour décider | 80, 50, 20, 10 | jamais admis ni loué | jamais admise ni louée |

La qualification textuelle du détecteur nécessite au moins deux contenus distincts, pas deux noms de fichier. Dans le cas inconnu, l'annexe reste disponible pour la revue d'une autre expression, mais n'est pas couverte pour l'expression qui commande l'embranchement. L'absence de recherche ne peut pas supprimer un contrôle utile. Les dossiers indépendants 50, 20 et 10 continuent dans les trois cas. Le 50 reste bloqué faute de citation exploitable ; les deux autres sont consommés. Le passage suivant ne rejoue rien.

Le [contrôleur](../../../jarvis/document_batch_fixture.py) revalide les résultats avant l'effet et la remise. Un résultat négatif ancien ou retiré ne dispense d'aucune étape. Un arrêt après la revue de l'auxiliaire ne permet pas d'accepter sa vue ou de jouer la cible. Une limite d'observations peut empêcher l'auxiliaire d'être admis même si le détecteur dit MET ; la cible attend alors sans nouveau bail. Les graphes possibles sont vérifiés avant le premier effet. [Contrat associé](../../../jarvis/document_findings_policy.py) : vérification bornée, même projet, pas d'ajout ad hoc de tâches ni d'accès hors scope.

**Régression :** [334 tests ciblés réussis](GREEN.log) sur 39 modules, dont neuf nouveaux cas d'embranchement. [78 objets épinglés](pins.json) ; Python 3.12.16, SQLite 3.55.0, Git 2.56.1, Linux x86_64. Comparaisons, budgets, copies et STOP sont toujours limités à des fixtures ; ni produit réel ni système partagé n'est qualifié.

C'est une première adaptation sur un **ensemble d'options déjà autorisées**, pas un planificateur qui invente des tâches ou un autre scheduler. L'identité et l'autorité réelles du lecteur, la reprise réconciliée et la qualification M01/M02 restent séparées. Pas d'Oracle, d'activation, de fusion ou de C2.
