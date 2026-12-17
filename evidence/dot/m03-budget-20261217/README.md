# M03 · Garder une réserve avant de lancer une observation documentaire

**Candidat DEV.** 1 unité = une page ou une recherche de groupe M04 sur des octets Git synthétiques. Le garde ne mesure pas les tokens, RAM, temps humain, coût, usage réseau ou lecture Git de préparation. Les deux unités retenues dans ce banc ne prétendent pas représenter la capacité d'une machine.

```sh
python3 -S -B -m tools.m03_budget_dev
PYTHONPATH="$PWD/tests:$PWD" python3 -S -B -m unittest -v test_document_batch_budget
```

[Deux exécutions du même jeu de cinq dossiers](terminal.json), même réserve de 2 :

| Total | Observation possible après réserve | Effet attendu mais réellement vérifié |
|---:|---:|---|
| 10 | 8 | Dossier 90 (9 observations) non admis. Le 80 (4) réussit, le 50 (4 réservées) s'arrête faute de citation exploitable ; ces 4 unités restent imputées. |
| 11 | 9 | Dossier 90 admis et consommé en 9 observations avec un seul bail. Rien d'autre n'est lancé. |

[Prévision](../../../jarvis/document_observation_budget.py) à partir des octets localement épinglés et de la géométrie UTF-8 du plan M04, avant admission. Les candidatures hors capacité ne masquent pas un dossier admissible moins coûteux. Pas de nouvel ordonnanceur ni de lecture réelle alternative. Pour la candidature choisie, [le service](../../../jarvis/document_service.py) recompare la géométrie attestée et le condensat du plan avant claim, puis limite physiquement le nombre d'invocations du lecteur local de **cette** tentative. Le résultat réussi doit rendre compte du plan entier. Un refus ou un retour ambigu ne rouvre aucun crédit. Une pause explicite reprend le même budget dans le même processus ; une archive n'est pas un budget de reprise.

[Essais](../../../tests/test_document_batch_budget.py) : budget nul sans admission ni lecture, deux plafonds dont l'effet diffère, refus d'un plafond d'une autre géométrie avant le bail, refus de la dixième lecture dans un bail de neuf, STOP prioritaire, budget cumulé malgré un résultat inconnu et deux critères contrôlés ensemble (preuve et plafond). Le travail 90 est disponible sans plafond, mais ne peut contourner le plafond par le worker générique.

**Régression :** [325 tests ciblés](GREEN.log) sur 38 modules, dont les dix nouveaux essais de budget et les recettes historiques du daemon et du pilote CLI bornés **dans le scratch local**, sans service installé, réseau Oracle ou modèle. [76 objets](pins.json) contrôlés. Les autres passes du projet ne sont pas additionnées. Python 3.12.16, SQLite 3.55.0, Git 2.56.1, Linux x86_64.

**Pas encore un budget de mission réelle.** Il faut une capacité observée et réservée hors du processus, des mesures de CPU/mémoire/temps et du travail de vérification, le rattachement à une même autorité et une réconciliation après interruption. Le compteur local ne doit pas servir à décider seul d'un accès au runtime. Aucun Oracle, élargissement de droit, activation de Dott, fusion ou C2.
