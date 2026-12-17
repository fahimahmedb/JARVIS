# M02 · Que traiter quand une preuve tombe ?

**Conseil de reprise utilisable en DEV, pas un lancement de tâche.** On compare les deux options présentées par le contrôleur, sans modifier son tableau. La priorité de C ne suffit plus : si la preuve de B est contestée, C en dépend et doit attendre. A reste acquis. La tâche indépendante D peut être proposée. Si D n’est pas admise, le résultat est `PARK`.

## Essai immédiat

Depuis la racine de cette branche, avec Python 3.12 et sa bibliothèque standard :

```sh
python3 -S -B tools/m02_mission_advice.py --texte < fixtures/m02/reprise-dev.json
```

```text
Prochaine tâche conseillée : D
Acquis conservés : A
À revérifier : B, C
C : à revérifier, prérequis non prouvé (dépend de B)
Simulation déterministe. Aucune exécution autorisée.
```

Sans `--texte`, la sortie JSON sert au consommateur. Ajouter `--candidate C` pour voir le refus de cette proposition (sortie 2), ou `--candidate D` pour vérifier la concordance (sortie 0). Un code 0 signifie **avis rendu**, y compris `PARK`, jamais feu vert d’exécution. La référence affichée lors d’un refus ne remplace pas la proposition.

## Raccord

- **Entrée contrôleur M03 → M02** : [exemple exact](../../../fixtures/m02/reprise-dev.json). Le contrôleur fournit l’identité du projet et de l’objectif, la capture courante, le signal de marche, la [projection M03](../../../evidence/oracle/reuse/m03-native-restore-20261213/strategic-run-boundary/late-dependency-dev/m03_graph_projection.py) avec l’impact Astra, les références des preuves de fin et deux options. `same_snapshot_attested` doit couvrir l’ensemble, y compris les permissions, le budget et la fraîcheur des faits. Les empreintes identifient les reçus **déjà vérifiés par l’appelant** : ni ce programme, ni une case cochée par un modèle n’en authentifient la provenance. Utiliser uniquement des données fictives.
- **Décision** : [advise(context, candidate=None)](../../../tools/m02_mission_advice.py) exige une option `ready`, permise, avec preuve de préparation et tous ses parents `done` prouvés. Un ancien reçu ne l’emporte pas sur une invalidation, même indirecte. Un parent masqué entraîne `UNKNOWN`. Une option bloquée n’empêche pas d’examiner l’autre dans un graphe complet. Les identifiants courts sont triés avant le passage au [comparateur M02 existant](../../../tools/m02_pilot_hermes_tool.py) : priorité 0–3, puis ordre lexical à égalité. L’outil historique reçoit toujours A puis B. Aucun changement de son schéma ni de [PR 98](https://github.com/fahimahmedb/JARVIS/pull/98).
- **Appel outillé facultatif en DEV** : depuis un environnement où `tools/` est déjà sur le chemin d’import, `m02_mission_advice.register(registry, read_current)` lie explicitement un tour à un lecteur de capture cohérente en lecture seule. Pas d’enregistrement à l’import, pas de remplacement d’outil. Le seul argument du modèle est `candidate` (l’un des deux identifiants ou `PARK`). Les preuves et permissions ne sont pas ses arguments. Le lecteur est rappelé à la consultation ; changement de sujet observé, perte de lecture ou STOP retirent ce tour, même si les anciennes données réapparaissent. Un tour neuf exige une liaison explicite dans un nouveau registre. Cette protection en mémoire ne détecte pas un aller-retour jamais observé et ne survit pas à un redémarrage.
- **Sortie** : le JSON distingue `ADVICE`, `PARK`, `BLOCK`, `UNKNOWN` et `STOP` ; aucun couple `decision/task_id` injectable dans un ordonnanceur. `execution_authorized` et `promotion` restent faux. Pas de seconde file ni de contrôle de droits autonomes. La CLI ponctuelle ne remplace pas la relecture du contrôleur.

## Vérification et limite de remise

Base [f4c015a3](https://github.com/fahimahmedb/JARVIS/commit/f4c015a33d55eaba33e0dae5d721d2738740f29a). [Scénarios DEV-PR-02 et DEV-CO-03 de la PR 5](https://github.com/fahimahmedb/JARVIS/blob/bff2ee0cd8ada57276f949162111e1b838d908d3/docs/oracle/M02_INTELLIGENCE_DEV.md) transposés en données synthétiques, pas en corpus d’évaluation. Vérification ciblée depuis la racine :

```sh
python3 -I -S -B tests/test_m02_mission_advice.py
```

[Journal et empreintes](../../../evidence/dot/m02-service-20261217/terminal.txt) : 16 tests, dont 256 configurations dans les deux ordres, sans compter chaque permutation comme une mission. Les tests relient le schéma SQLite du dépôt en mémoire, la projection M03 en transaction de lecture, l’extrait Astra, la référence et l’adaptateur M02 exacts. Le vocabulaire Hermes et le registre sont des doubles. Les sources ont été chargées en mémoire ; la CLI a aussi été appelée avec son entrée standard dans des processus séparés. Les deux défauts intermédiaires corrigés sont consignés : classement d’un JSON mal formé pour l’interface et réutilisation d’un tour après restauration.

**Limite** : ce service déterministe ne fait pas tourner Hermes–Qwen, ne qualifie ni C1, ni C2, ni un niveau d’intelligence. Pour le raccord natif, M03 doit pouvoir fournir les faits vérifiés d’une capture cohérente ; le comportement du registre et du fournisseur réels reste à éprouver dans une recette admise avec M02. M01 conserve le blocage de qualification de boucle. Aucune activation, aucun effet sur Oracle, aucun changement de droit ou du STOP C2. Pour revenir à la référence précédente, ne pas charger le module : aucun composant existant n’a été modifié.
