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

**Pour la reprise, utiliser `read_m03_pair` plutôt qu’une priorité recopiée.** Deux cartes peuvent échanger leurs priorités sans changement du graphe M03 ni de l’identifiant déclaré de la capture. L’ancienne réponse paraît alors plausible, mais la tâche utile a changé. Le [cas exécutable](../../../tests/test_m02_mission_advice.py#L149) reproduit ce changement entre deux lectures du même tableau. Le premier tour refuse la réponse périmée ; une nouvelle consultation compare les options actuelles.

- **Source M03 → M02** : [exemple de lecture](../../../tests/test_m02_mission_advice.py#L82). Le contrôleur conserve sa transaction de lecture sur SQLite synthétique `:memory:`. Il passe à `read_m03_pair` le projecteur et la fonction d’impact de confiance, les changements observés, le périmètre attesté et les faits **sans** projection ni priorité. Le module lit les deux priorités dans le même projet et le même tenant, sur la connexion déjà en lecture seule. Pas de nouveau fichier, aucune ouverture de base par M02. Si la transaction disparaît, qu’une base nommée ou attachée est visible, qu’une priorité est fournie par l’appelant ou qu’une valeur sort du domaine, la capture est indisponible. Les contrôles ponctuels ne prouvent pas qu’un projecteur tiers a conservé la même transaction : utiliser les fonctions épinglées.
- **Relecture hors ligne** : [exemple exact](../../../fixtures/m02/reprise-dev.json). La CLI reçoit une exportation synthétique complète incluant les priorités déjà lues, l’identité du projet et de l’objectif, la capture, le signal de marche, la [projection M03](../../../evidence/oracle/reuse/m03-native-restore-20261213/strategic-run-boundary/late-dependency-dev/m03_graph_projection.py) avec l’impact Astra, les références des preuves de fin et deux options. `same_snapshot_attested` doit couvrir l’ensemble, y compris les permissions, le budget et la fraîcheur des faits. Les empreintes identifient les reçus **déjà vérifiés par l’appelant** : ni ce programme, ni une case cochée par un modèle n’en authentifient la provenance. Utiliser uniquement des données fictives.
- **Décision** : [advise(context, candidate=None)](../../../tools/m02_mission_advice.py) exige une option `ready`, permise, avec preuve de préparation et tous ses parents `done` prouvés. Un ancien reçu ne l’emporte pas sur une invalidation, même indirecte. Un parent masqué entraîne `UNKNOWN`. Une option bloquée n’empêche pas d’examiner l’autre dans un graphe complet. Les identifiants courts sont triés avant le passage au [comparateur M02 existant](../../../tools/m02_pilot_hermes_tool.py) : priorité 0–3, puis ordre lexical à égalité. L’outil historique reçoit toujours A puis B. Aucun changement de son schéma ni de [PR 98](https://github.com/fahimahmedb/JARVIS/pull/98).
- **Appel outillé DEV** : `bind_hermes_turn(native, read_current)` inscrit l’outil pour un seul tour dans le registre Hermes existant, ici chargé à son commit épinglé hors ligne. Le contrôleur voit les deux identifiants ; le modèle ne reçoit que les alias A/B/PARK, le verdict et les motifs des deux options, jamais le graphe ni les reçus. Le rappel vérifie le tour, le profil et l’inscription avant et après lecture. La sortie du tour retire l’inscription si elle lui appartient encore et rend inerte une ancienne référence au rappel. Si les priorités changent, l’accès est perdu ou STOP est observé, un nouveau tour doit être préparé ; le retour des anciennes valeurs ne réactive pas l’ancien rappel. La portée hébergée refusée par Hermes le reste. `register` n’est plus utilisable avec le registre natif partagé : il est réservé au registre double des tests.
- **Sortie** : le JSON distingue `ADVICE`, `PARK`, `BLOCK`, `UNKNOWN` et `STOP` ; aucun couple `decision/task_id` injectable dans un ordonnanceur. `execution_authorized` et `promotion` restent faux. Pas de seconde file ni de contrôle de droits autonomes. La CLI ponctuelle ne remplace pas la relecture du contrôleur : elle ne peut pas découvrir qu’une priorité inscrite dans le fichier est périmée.

### Consommer le conseil dans le registre Hermes

Le module ne se charge pas automatiquement et ne démarre aucun agent. Voici la forme du raccord dans un contrôleur de **fixture synthétique, local et autorisé**. `native` est le module du registre ; `read_current` ouvre la lecture de la capture courante sous les gardes du contrôleur et utilise `read_m03_pair`.

```python
with bind_hermes_turn(native, read_current) as turn:
    # turn.alternatives associe A et B aux deux cartes pour le contrôleur.
    schema = native.registry.get_definitions({turn.name})
    # Exemple sans modèle, choix déjà fourni depuis l'interface :
    response = native.registry.dispatch(turn.name, {"candidate": "B"})
```

Utiliser le résultat durant ce même tour. Pour la fixture documentée : `A=C`, `B=D`; `B` concorde, `A` est refusé. Ne jamais utiliser un avis comme un ordre ou un remplacement de la décision. Le contrôle de portée ne remplace ni une admission, ni le verrou du contrôleur. Pas de garantie si une invalidation n’est jamais observée ou si un tiers de confiance réutilise délibérément l’espace du tour.

## Vérification et limite de remise

Base [f4c015a3](https://github.com/fahimahmedb/JARVIS/commit/f4c015a33d55eaba33e0dae5d721d2738740f29a). [Scénarios DEV-PR-02 et DEV-CO-03 de la PR 5](https://github.com/fahimahmedb/JARVIS/blob/bff2ee0cd8ada57276f949162111e1b838d908d3/docs/oracle/M02_INTELLIGENCE_DEV.md) transposés en données synthétiques, pas en corpus d’évaluation. Vérification ciblée depuis la racine :

```sh
python3 -I -S -B tests/test_m02_mission_advice.py
```

[Journal actuel et empreintes](../../../evidence/dot/m02-service-20261217/priority.txt) : **21 tests**, dont les cas du [premier parcours à 16 tests](../../../evidence/dot/m02-service-20261217/terminal.txt) et cinq contrôles du raccord aux priorités. Un test parcourt 256 configurations dans les deux ordres : ce ne sont pas 512 missions. Les tests relient le schéma SQLite du dépôt en mémoire, la projection M03 en transaction de lecture, l’extrait Astra, la référence et l’adaptateur M02 exacts. Dans ces 21 tests, le vocabulaire Hermes et le registre sont des doubles. Les composants exacts font l'objet du lot distinct ci-dessous. Les sources ont été chargées en mémoire ; la CLI a aussi été appelée avec son entrée standard dans des processus séparés. Les journaux distinguent les anciens essais négatifs et le résultat final : entrée invalide, tour retiré après restauration, priorité recopiée et transaction interrompue.

[Journal du raccord](../../../evidence/dot/m02-service-20261217/native-turn.txt) : **12 tests** supplémentaires sur le registre, le contrôle d’arguments, les portées et le vocabulaire Hermes **aux blobs exacts**. Deux consommateurs simultanés obtiennent chacun leur conseil et aucune inscription ne reste dans leur espace. Le témoin utilise des données fictives et une base SQLite en mémoire ; aucun agent ou backend Hermes n’est démarré. Si la copie Hermes épinglée `750c82d8c6ea29fe0d431cd71d4baef86692eb64` est déjà disponible localement, exécuter :

```sh
python3 -I -S -B tests/m02_native_advice_turn.py /chemin/vers/copie-hermes-epinglee
```

**Limite** : ce service déterministe ne fait pas tourner Hermes–Qwen, ne qualifie ni C1, ni C2, ni un niveau d’intelligence. Pour la recette native complète, M03 doit fournir les faits vérifiés d’une capture cohérente et le contrôleur doit rester l’unique autorité. La boucle agent–fournisseur reste à éprouver dans une recette admise avec M02. M01 conserve le blocage de qualification de boucle. Aucune activation, aucun effet sur Oracle, aucun changement de droit ou du STOP C2. Pour revenir à la référence précédente, ne pas charger le module : aucun composant existant n’a été modifié.

Pour une comparaison documentaire déjà archivée par M03, voir [le prochain contrôle D04](PROCHAINE_OBSERVATION_D04_DEV.md) : sélection d’une seule observation utile et recalcul sur les octets de la fixture épinglée.
