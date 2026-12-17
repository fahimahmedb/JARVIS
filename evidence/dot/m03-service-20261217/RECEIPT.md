# M03 · Une mission documentaire DEV jusqu’à la lecture du résultat

**Verdict : parcours local intégré et exercé. Pas de service permanent, de déploiement ou de qualification de mission réelle.** Cette branche est un candidat autonome sur `f4c015a33d55eaba33e0dae5d721d2738740f29a`. Les fichiers sont dans le package, pas des diffs à réassembler. Le chemin par défaut ne déclenche pas la nouvelle route. Aucune commande Oracle, activation Hermes, inférence, dépense ou installation.

## Ce qu’on peut faire ici

Depuis la racine du candidat, Python standard et Git, dans un répertoire de développement isolé :

```sh
python3 -S -B -m tools.m03_document_cycle_dev --compare
python3 -S -B -m tools.m03_document_cycle_dev --compare --html
python3 -S -B -m tools.m03_document_cycle_dev --compare --brief-html
```

Chaque invocation crée puis nettoie ses propres données synthétiques Git et SQLite, avec un nouvel identifiant de tentative. **Ne pas confondre deux exécutions.** La [capture JSON](terminal.json), la [lecture d’un document](consultation.html) et la [comparaison lisible](comparaison.html) jointes proviennent du même appel à `run(compare=True, capture=True)`. L’HTML est une capture hors ligne, pas une voie de pilotage ou un accès au contenu réel. Pour reproduire la question nominale historique, omettre `--compare`.

La question de comparaison est fixée avant la lecture : un terme figure-t-il dans **au moins deux contenus distincts** ? Trois chemins, mais A et B ont les mêmes octets. L’assertion concerne les correspondances littérales, pas l’indépendance des sources ni la vérité de l’énoncé.

| Terme | Résultat consommé | Pourquoi |
|---|---|---|
| `proof` | MET · 2/2 | Présent dans les deux contenus différents. |
| `alpha` | UNKNOWN · de 1 à 2 | Deux chemins positifs sont deux copies du même contenu. C n’a pas été interrogé pour ce terme. |
| `gamma` | BELOW · 1/2 | C est positif, A négatif ; B a les mêmes octets que A. |
| `delta` | BELOW · 0/2 | Les deux contenus sont couverts et aucun ne correspond. |

## Quelle chaîne a vraiment été exécutée ?

1. [Pilote de fixture](../../../tools/m03_document_cycle_dev.py) : objectif, version, manifeste, seuil et chemin sélectionné, livrés au contrôleur séparément du résultat. Identité synthétique seulement ; aucun authentificateur externe simulé comme acquis.
2. [Supervisor.cycle](../../../jarvis/supervisor.py) reçoit explicitement la mission sur une ligne déjà admise. [Store.run_once](../../../jarvis/core.py) conserve son sélecteur équitable. Le contrôle transactionnel diffère un plan dépassé plutôt que de reprendre un autre travail. La prise de bail inscrit simultanément une intention personnalisée pour la tentative. La liaison vérifie profil, source, provenance, révision, affinité de thread et STOP. Les choix de présentation sont journalisés avant la première observation de service.
3. [Service M03](../../../jarvis/document_service.py) → [M04](../../../jarvis/m04_mission.py) : une remise du bail déjà pris. Cinq pages puis trois recherches groupées, **huit observations locales**, pas huit GET. Les octets de ces lectures accompagnent les réponses brutes jusqu’à [M06](../../../jarvis/m06_review.py). Pas de chargement d’un paquet historique comme résultat courant. Le verdict de texte est lié à la tentative, au profil, à la génération, au propriétaire et à la version. Une citation de texte par chemin, pas une citation par expression.
4. Le service inscrit l’avis M06 avant [la comparaison M04](../../../jarvis/m04_findings.py) et [la consultation M05](../../../jarvis/dashboard.py). Il relit l’avis, vérifie le bail, l’autorité et la révision, puis compare le résultat du document racine à la fixture locale du Store. L’événement de rendu et le reçu local partagent la transaction terminale. Le contrôle final avant remise retire les résultats visibles si un STOP ou une révision est intervenu, sans réécrire un reçu déjà validé.
5. Le **seul** `DONE_VERIFIED` concerne la tâche locale `sha256` (ou `line_count` dans le test dédié), raison `D04_DEV_LOCAL_CHECK_ONLY`. Sur la capture, un seul `LEASED`, owner `supervisor-worker`, génération 1, tentative `07f81ccf0af9a5e35ac92980e80791900ae67ab2ea1ab4d741d2ae4bc596f185`, archive `b769080f191101ef2643fe708e7b4ba4b9fe24a15eb5215bbb6470bc70a5fa40`. La base est fermée puis rouverte avec l’empreinte retenue par l’appelant. La relecture ne retourne ni document ni droit de recommencer. Le verdict d’autorité reste faux et la mission réelle `NOT_EXECUTED`.

## Refus et reprise

- [Essais d’intégration](../../../tests/test_document_service.py) : dérive de profil, d’objectif ou de source ; collision de file avec un autre Store, refus de validation d’une autre tentative de même profil, perte d’une trace, STOP/reprise, expiration, rendu refusé et maintien du travail indépendant.
- Coupure réelle du **processus de test local** après l’insertion du reçu et avant le COMMIT : l’avis M06 déjà durable demeure, mais ni reçu terminal ni rendu validé. Après expiration, la tâche ambiguë est bloquée, sans second essai.
- Un ancien snapshot intégral peut être cohérent mais ne peut pas démontrer qu’aucun effet n’a eu lieu. La route DEV exige le Store créé ici ; une base rouverte n’est jamais une nouvelle autorité de traitement documentaire. La comparaison d’une archive n’est pas une preuve de lignée authentifiée. En cas d’incertitude : conserver marqueurs et STOP, retirer la vue, réconcilier hors de la copie avant toute décision, **pas de rejeu automatique**.

## Sources et compatibilité

- Mandat de travail [M03](https://github.com/fahimahmedb/JARVIS/blob/282082a2888d10457f11be44f089ce669499c860/roles/m03-autonomie-direction.md) de la proposition de six rôles. Ni adoption de cette PR ni changement du registre.
- [Capsule](https://github.com/fahimahmedb/JARVIS/tree/072b166c1936a3065cd025dfa57a66f8c18a09a9/evidence/m03/catalog-consumer-regression-relay1714-20261216/source) et [six corrections M03](https://github.com/fahimahmedb/JARVIS/blob/e73eb162226d07c40111c6db275ae07dc0b12c42/evidence/dot/m03-fair-claim-20261217/ASSEMBLY.md) recomposées en isolation. Avant ce raccord : core `06c80617c2ee1d2de9c1f59bbc0122cf47b5bf53`, module `471a79d989c14c1114922d9b393d09ec4a50388e`, superviseur `c96bd43fce9ea9127fceeff18bc77f6eeb53315d`.
- [PR99](https://github.com/fahimahmedb/JARVIS/pull/99) à `a1b8c0c180a0661059223985c967eef91091ef9b` : les trois recouvrements (`core.py`, `supervisor.py`, `test_supervisor.py`) concernent l’escalade T8 et ses tests. Ce candidat conserve le protocole de sélection déterministe de main ; il n’introduit ni `ESCALATE`, ni second modèle, ni son transport. T8 non qualifié. [PR106](https://github.com/fahimahmedb/JARVIS/pull/106) à `146085b8dd14e7615c3d11513d5d74e46ef8b8a1` : reprise de la quarantaine STOP et de ses deux attentes de non-rejeu dans `test_core.py`. Ce changement du comportement de base exige revue avant fusion.
- Objets réutilisés **sans modification** : projection [Hermes M04](https://github.com/fahimahmedb/JARVIS/blob/0368c7cc2661c09f43cd033e37a2e78dff332b5b/jarvis/hermes_document.py) au blob requis `0fb21b03` plutôt que `e77afaed` de main, [M04 mission](https://github.com/fahimahmedb/JARVIS/blob/d6364ae4ad86954996f2dd42e1f455168338fcc0/jarvis/m04_mission.py), [comparaison](https://github.com/fahimahmedb/JARVIS/blob/ee40f714b4726265f676fb48d9da42531b0f18c7/jarvis/m04_findings.py), [M06](https://github.com/fahimahmedb/JARVIS/blob/935578c49c64e07c9db7bff011ea911e77912f7f/jarvis/m06_review.py), [M05](https://github.com/fahimahmedb/JARVIS/blob/77a193d5800c20c5fa6354955ce5fc56cec89b55/jarvis/dashboard.py), [rendu comparatif M05](https://github.com/fahimahmedb/JARVIS/blob/eeb2f2d6882a06a02379d0cf827e4a735880fcd3/dev/m05/render_brief.py). Le profil vérifie les fichiers de projection et de citation locaux ; cela n’authentifie pas un système en production.
- Le double de registre historique ne modélisait pas la restauration conditionnelle. Erreur effectivement reproduite, puis [double ajusté par M04](https://github.com/fahimahmedb/JARVIS/blob/2d2ed31da98adcf8a13b2960554db41a4130d6b2/dev/m04/test_m04_projection_controller.py.txt), 30 lignes ajoutées, dont deux tests, sans changer l’attendu historique de 11 appels simulés. Pas d’adoption du cache séparé.

## Contrôle reproductible et limite

[Contrôles rouges ciblés](RED.log) : absence de point d’entrée sur l’assemblage historique et incompatibilité du double initial. [Suite finale](GREEN.log) : **267/267**, dont 39 cas M03 liés au service, 228 régressions ciblées, sans exclusion au sein des 32 modules sélectionnés. Les passes antérieures ne sont pas additionnées. Python 3.12.16, SQLite 3.55.0 sérialisé, Git 2.56.1, Linux x86_64. [Empreintes Git des 63 fichiers du banc](pins.json) contrôlées avant et après. Il s’agit du package importé depuis les fichiers sélectionnés, **pas de tous les tests du dépôt** : aucune activation de registre natif, modèle, service partagé, iPhone ou Oracle. Les tests de contrôleur utilisent des doubles locaux. Exemple depuis la racine du candidat, dans un espace DEV isolé :

```sh
PYTHONPATH="$PWD/tests:$PWD" python3 -S -B -m unittest -v test_document_service test_challenge test_core test_dashboard_freshness test_dashboard_freshness_store test_dashboard_rg04 test_dashboard_rg04_store test_dashboard_temporal test_dashboard_temporal_store test_m04_canonical_projection test_m04_common_page_cuts test_m04_controller test_m04_cross_query test_m04_disjoint_coordinates test_m04_document_tool test_m04_find_intervals test_m04_find_semantics test_m04_github_reader test_m04_head_drift_latch test_m04_known_line_end test_m04_literal_inclusion test_m04_mission_budget test_m04_partial_visible_witness test_m04_projection_controller test_m04_projection_intervals test_m04_reader test_m04_search_anchor test_m04_visible_witness test_memory test_supervisor test_tools test_worker 2>&1
```

**Premier seuil restant :** aucune autorité de demande et de version authentifiée hors fixture, ni autorisation de la chaîne de lecture native. Avant promotion, prouver l’identité réelle du contrôleur et du runtime admis, l’isolement et les droits du lecteur, la continuité du même bail et la réconciliation indépendante de la lignée, ainsi que l’usage du résultat hors fixture. Revue indépendante et qualification M02 distinctes. M01 garde la qualification de boucle. C2 STOP / T03 NON_EXECUTED / T04 BLOCK / N4 et N5 BLOCK inchangés.

**Retour arrière :** ne pas adopter cette branche ; aucun changement de main ni migration de base existante. Les répertoires Git/SQLite temporaires du pilote sont nettoyés ; ne pas réutiliser un état de test comme ordonnanceur réel.
