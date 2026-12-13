# ASTRA R&D INTELLIGENCE · JARVIS

**13 décembre 2026 · Recherche et préconstruction isolées · Aucune activation**

La meilleure première intervention est de fiabiliser la citation qui sert à juger une réponse. Une négation peut actuellement être séparée de la phrase citée par le lecteur DEV. Une citation qui se chevauche avec elle-même peut être prise pour une occurrence unique. La variante corrige les écarts observés sur deux voies du contrôleur avec des données synthétiques. Cette conclusion concerne le lecteur. La progression du modèle reste à mesurer.

## Décisions en une page

| Décision envisagée | Appui concret | Ce qui reste inconnu |
|---|---|---|
| Tester d’abord la correction M06 sur le chemin M04 réellement employé | 13 divergences sur 27 cas ciblés, puis 0. Sur 1 008 couples courts, 32 puis 0. [Diff isolé](patches/receipt.diff) | Fréquence réelle, convention LF acceptable sur tous les formats, qualité de lecture par Qwen |
| Comparer séparément B/B+skill puis B/E selon les admissions existantes | Paquet F29 déjà préparé. La référence E peut devenir périmée après modification du budget. 32 mélanges de périmètre détectés. | Réduction du rework, effet sur les missions et coût réel |
| Calculer sans modèle quand une règle explicite suffit | Valeur de deux lectures comparée à l’énumération de politiques. Effet rare sur tables générées et très sensible au coût. | Validité des scénarios, préférences et fiabilité des signaux du monde réel |
| Laisser de côté les débats systématiques, la migration immédiate et la borne de présélection | Sur les petites tables, la borne écarte 227 explorations sur 240 mais prend plus de temps que le calcul exact. | Nouvelle frontière de coût si les tâches ou le matériel changent |

**Un essai qui distingue recherche et raisonnement.** Dans deux reçus synthétiques, chercher « A-9 » masque la décision et chercher « décision définitive » la montre. Introduire une légende avant le verdict inverse ce résultat. M04 et M06 le confirment sur leurs fonctions réelles. Un meilleur choix du terme recherché peut apporter la preuve en un seul appel. La capacité de Qwen à faire ce choix reste inconnue. [Tableau et contrôles](EXPERIMENTS.md).

**Première décision proposée après la bêta.** Consulter [la transmission](HANDOFF.md). Si le lecteur est effectivement utilisé, confronter le diff au contrôleur natif sans modifier les droits. Fixer la même garde dans les deux bras, puis une paire B/B+skill sur reçu négatif et positif. Les campagnes historiques gardent leur priorité propre. Aucun bénéfice de Qwen, résultat TI, niveau N1–N5, activation ou admission opérationnelle n’est revendiqué.

## Lecture du dossier

- [Existant et preuves Git](EXISTANT.md) — versions, journaux primaires, coordination et frontières M01–M06.
- [Recherche sur les neuf axes](RESEARCH.md) et [références vérifiées](SOURCES.md) — résultats contradictoires, portée et conditions de transfert.
- [Quatre fiches et leurs contre-exemples](MECHANISMS.md) — delta, coût, risques et choix de réemploi.
- [Expériences](EXPERIMENTS.md) — résultats observés, Pareto, protocole TI01–08, séparation calcul, information, compétence et modèle.
- [Passation](HANDOFF.md) — ordre de qualification proposé, jalons, points de raccordement et repli.
- [Synthèse PDF](Synthese-Astra.pdf) — lecture rapide de la décision et des mesures.

## Reproduire sans le dépôt privé

Depuis le dossier décompressé, avec Python standard. Version exécutée 3.12.16 sous Linux x86_64. Aucun service, téléchargement, poids, package tiers ni compte requis. Les scripts de mesure produisent du JSON. Les temps d’exécution varient selon la machine et la charge. Les redirections vont à côté du dossier pour garder les preuves originales intactes.

```sh
python3 -B -m unittest discover -s tests -v
python3 -I -B measure.py > ../astra-dev-recalcule.json
python3 -I -B sensitivity.py > ../astra-sensibilite-recalculee.json
python3 -I -B tests/transfer.py > ../astra-transfert-recalcule.json
```

`measure.py` recalcule les scénarios, l’exemple statistique fictif et les micro-mesures. Il consomme les durées historiques déjà consignées dans `evidence/replay.json` uniquement pour les deux calculs conditionnels de rendement. Les 25 méthodes sont autonomes. Elles ne reproduisent pas l’import des modules privés.

## Vérification optionnelle avec les sources autorisées

`replay.py` utilise une copie locale de 13 fichiers vérifiés par Git et SHA-256, listés sous `NEED`, depuis le commit `f58ab30710f217b11912e5251eb3dccac63ac885`. Il copie uniquement ces entrées dans un répertoire temporaire, exécute la voie de référence puis la fonction modifiée en mémoire, vérifie le diff et détruit sa copie. La fonction de feedback est facultative. Pour l’inclure, fournir le bloc Python seul du [commentaire 7678932841](https://github.com/fahimahmedb/JARVIS/pull/23#issuecomment-7678932841), avec fin de ligne LF finale, 1 269 octets. L’exécution refuse un autre hash. Utiliser exclusivement des sources contrôlées dans un environnement isolé. Le script ne télécharge rien et ne lit aucun corpus final.

```sh
python3 -I -B replay.py --source "$SOURCE_JARVIS" --feedback "$FEEDBACK_M02" > ../astra-controle.json
python3 -I -B replay.py --source "$SOURCE_JARVIS" --show-diff
```

L’archive ne redistribue ni le dépôt complet, ni les poids, ni les journaux privés bruts. Le rapport [replay.json](evidence/replay.json) conserve les observations nécessaires à la comparaison. Les fichiers `tests/` et `evidence/transfer-dev.json` contiennent des réponses connues, réservées au développement. Les identifiants Git synthétiques ne sont pas des autorisations.

## Point de reprise

[Manifeste](SHA256SUMS), [état de clôture](evidence/closing.json) et [sortie des tests](evidence/unit.log). Aucune branche, PR, tâche ou requête aux responsables n’a été créée. En cas de reprise, comparer uniquement les entrées réellement consommées et les contrats affectés. Si un mécanisme est déjà couvert par le chemin actuel, conserver ses tests discriminants et écarter la duplication.
