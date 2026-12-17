# M04 | Comparer des libellés sans transformer leur fréquence en décision

**Résultat utile :** lorsque deux formulations méritent d’être rapprochées, la commande les garde toutes les deux avec les lignes à relire, y compris si l’une est minoritaire ou sous le seuil. Elle ne déduit ni le sens des phrases ni la décision qui fait autorité.

## Essayer en une commande

Depuis la racine de cette branche avec Git et Python 3.12 (bibliothèque standard, sans jeton) :

```sh
python3 -B -S -m dev.m04.owner_scenario
```

[Ce scénario](owner_scenario.py) crée, utilise et retire un dépôt Git temporaire. Il ne consulte pas les fichiers du vrai projet. Il reproduit **les dimensions** du [jeu de charge documentaire](../../tests/test_m04_mission_budget.py), pas les textes réels. Il appelle le point d’entrée du pilote hors ligne et le même [rendu en français](../../jarvis/m04_comparison.py) que l’option ci-dessous. L’objectif et le résultat attendu sont figés avant le calcul : pour sept pièces différentes et un seuil de deux contenus, retrouver respectivement **4, 3, 0 et 7** contenus pour les quatre requêtes littérales. Les références sont vérifiées séparément sur les octets générés. Dans la troisième pièce fictive, le « É » de `L06=REFUSÉ` chevaucherait la coupure nominale ; la correspondance doit conserver les pages 10 et 11 et la ligne LF 2254. Le SHA de la source synthétique et l’état du répertoire doivent être inchangés à la fin.

## Utiliser le pilote hors ligne

Sur une sélection de confiance déjà autorisée, conserver les paramètres habituels de [`jarvis.owner_document`](../../jarvis/owner_document.py) : `--repo-root` ou `--capture`, `--commit` au SHA vérifié, et un `--source chemin=blob` par pièce. Ajouter par exemple :

```text
--find 'L06=ADMIS' --find 'L06=REFUSÉ' --minimum-contents 2 --compare-fr
```

Les deux premiers libellés sont comparés. On peut en joindre deux autres comme compléments. Respect de la casse et des caractères exacts, une ligne par LF. Un libellé inclus dans l’autre (p. ex. « admis » / « non admis »), un terme vide, les pages explicites, le mode live ou un seuil invalide font refuser la comparaison plutôt que produire une lecture trompeuse. Les copies identiques ne comptent qu’une fois. Un terme non vérifié dans un contenu ne devient pas une absence. Si l’un des libellés manque, la synthèse distingue sa non-détection de l’absence de contrôle. Les seuils ne servent ni à élire une majorité ni à transformer une citation en consigne.

La sortie compacte affiche les libellés demandés, les références et le nombre de lignes omises, **pas** le texte des documents. Retirer `--compare-fr` pour retrouver le JSON avec les métadonnées et extraits bornés. Une capture demeure historique. Aucun lancement réseau, changement de droit ou accès live n’est ajouté ; le pilote livré précédemment sur Mac n’a pas été modifié. Sans les nouvelles options, le format JSON usuel est conservé.

## Même jeu, parcours complet de développement

Dans une copie **isolée** du [candidat autonome M03](https://github.com/fahimahmedb/JARVIS/tree/372bf191360f171703d4cae08b22d6dcaf26e5cf), ajouter seulement ces deux fichiers de la présente version M04, aux mêmes chemins :

| Fichier | Blob Git testé |
| --- | --- |
| [`dev/m04/owner_scenario.py`](owner_scenario.py) | `e3b357eef8d361cc05aeb782828be13de5767cc0` |
| [`jarvis/m04_comparison.py`](../../jarvis/m04_comparison.py) | `49de29ad026db4f00f0a484b0c2009f678c51cd1` |

```sh
python3 -B -S -m dev.m04.owner_scenario --cycle
```

La commande sans `--cycle` est celle de cette branche M04. La commande **avec** `--cycle` exige l’assemblage M03 ; son absence entraîne un refus, jamais un retour silencieux au pilote. Les vingt fichiers de dépendances de cet essai correspondent aux [empreintes M03](https://github.com/fahimahmedb/JARVIS/blob/372bf191360f171703d4cae08b22d6dcaf26e5cf/evidence/dot/m03-service-20261217/pins.json). M04 fournit déjà à cet assemblage `m04_mission.py` et `m04_findings.py`, inchangés. M03 reçoit une tâche locale unique sur la racine synthétique `ETAT.md`, la question, la version, les sources ordonnées, le choix individuel et l’autorisation synthétique distincte de comparaison agrégée. Il garde seul la main sur le bail et la vérification locale de l’empreinte.

Le parcours a observé **18 pages + 7 recherches groupées** (25 observations logiques, pas des GET), sept citations M06 de texte sur sept chemins et deux vues M05. Les tests comparent les empreintes des deux rendus et du bilan à celles conservées par le contrôleur. Ils vérifient que l’aperçu individuel ne montre que la pièce 3 et que la comparaison HTML conserve les quatre comptes. Une vérification distincte relit le reçu de la même tentative après réouverture SQLite, sans autoriser reprise ni rejeu. Aucun deuxième bail. Un nouveau lancement volontaire crée des données et une tentative synthétiques neuves ; l’empreinte d’archive n’est donc pas constante.

### Sortie observée du cycle DEV

```text
SYNTHÉTIQUE | CYCLE DEV | 218481 octets
À rapprocher : les deux libellés apparaissent. Ne pas décider à la majorité.
JARVIS @ e356c6e151ae10520739e9d084512e0dcdab5a90 | essai DEV synthétique, revue de texte par chemin
7 chemins ; 7 contenus distincts. Seuil littéral : 2.
Recherche littérale sensible à la casse ; actualité distante non vérifiée.
1. 'L06=ADMIS' : 4 contenus, seuil atteint.
   Lignes LF : MANDAT.md:115 ; ROADMAP.md:122 ; evidence/lot-06/DELIVERY.md:7 ; evidence/lot-06/tests-focused.log:8
2. 'L06=REFUSÉ' : 3 contenus, seuil atteint.
   Lignes LF : ETAT.md:2254 ; docs/oracle/reuse/CAPABILITES.md:172 ; docs/lot-06/03_SFD.md:16
Complément 1. 'L06=REPORTÉ' : 0 contenu, seuil non atteint.
Complément 2. 'L06' : 7 contenus, seuil atteint.
   Lignes LF : MANDAT.md:115 ; ROADMAP.md:122 ; ETAT.md:2254 ; docs/oracle/reuse/CAPABILITES.md:172 ; docs/lot-06/03_SFD.md:16 ; evidence/lot-06/DELIVERY.md:7 ; evidence/lot-06/tests-focused.log:8
Suite : Comparer les dates, le périmètre et l’autorité des passages cités.
Limites : sens non vérifié, indépendance inconnue, aucune autorisation déduite.
Un seul bail, 25 observations et 7 chemins cités.
Contrôle local du fichier racine uniquement. Aucune clôture de mission réelle.
Archive DEV relue sans reprise ni rejeu : 37ddda7955ce438e0a0e2474a760771abcbc00b40dfdb428377fc6915674b02b
```

### Contrôles et limites

- La nouvelle option était refusée par le pilote antérieur (`OWNER_DOCUMENT_ARGUMENTS_INVALID`). Après modification : 8/8 méthodes du [test du pilote enrichi](../../tests/test_m04_findings.py) et 8/8 du [pilote initial](../../tests/test_m04_owner_document.py). Les cas couvrent notamment les deux positions d’un libellé isolé, aucun libellé, les caractères de contrôle, le refus avant lecture et la capture historique. Un [cas supplémentaire après revue](test_m04_service_findings.py) conserve le verdict indéterminé lorsque la seconde lecture n’a pas été demandée partout. Les cinq méthodes initiales de ce dernier fichier sont documentées dans [le journal précédent](SERVICE.log).
- [Relecture distincte M06](https://github.com/fahimahmedb/JARVIS/blob/94fe0971f3aa2110ff937fcc247fb53337c1a0eb/dev/m06/ACCEPTANCE.md) du calcul antérieur sous profil M03. Elle ne vaut pas évaluation indépendante de la nouvelle option française. Les vérifications du présent scénario sont celles de l’auteur.
- Chaque chemin de cette fixture a au moins une **citation de texte**, pas une preuve par libellé. L’absence de `REPORTÉ` est une absence littérale dans ces données, pas une citation positive ; un chemin sans correspondance citable ne satisfait pas le contrat du cycle M03. Pas d’ajout de terme automatique pour contourner ce refus.
- **Ce qui manque pour une mission réelle :** admission explicite d’une question bornée, identité en lecture seule et autorité à l’usage, SHA et périmètre réellement autorisés, revue indépendante du sens et validation de l’utilité. Le succès local ne prouve ni lecture agentique du vrai dépôt, ni capacité Hermes–Qwen, ni affichage iPhone, ni disponibilité distante. `DONE_VERIFIED` ne concerne que le contrôle local synthétique du fichier racine.
