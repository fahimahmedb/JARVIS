# Astra III · Recherche appliquée

Branche `research/astra-intelligence-phase3`, issue de [la passation](../phase2/HANDOFF.md) `53dfe5207c9c647bb63bbaa8db9f4cb520ea57cd`. Astra I `b29742e7f235d93474345e0c4c046704470565e0` et Astra II restent intactes. [Décisions A–I](../phase2/INVENTAIRE.md) et [références](../phase2/SOURCES.md) conservées. Toutes les mesures Astra III concernent des données DEV connues. Aucune campagne sur un modèle, aucune nouvelle permission. R08 peut consommer les raccords sur décision de ses titulaires. Les niveaux N4 et N5 restent sans attribution.

## Réconciliation au 15 décembre 2026 à 01 h 31 UTC

[Relevé compact](evidence/start.json) de 146 têtes, 81 PR et 630 nouveaux identifiants de commentaire de [#21](https://github.com/fahimahmedb/JARVIS/issues/21) depuis 7697240977. Les numéros ci-dessous renvoient à ces commentaires. Les résultats des autres rôles sont rapportés, sans cumul avec les essais Astra. Une PR fermée ne suffit pas à démontrer son intégration. Les contenus intégrés ont été recherchés dans main `d8e3a3b80f979d3db49741bd7862a57bf6addaab`. Consignes `60aacdfab4617ce65fbb07360c2ab221e604d411`. M02 puis M03 ont priorité sur la RAM ARM. Le préalable organisationnel global au lancement a été retiré. Toute condition technique effective demeure applicable. R4 non admis au dernier reçu M03. Astra reste en local isolé.

| Rôle | Dernière preuve utile à cette reprise et conséquence pour Astra |
|---|---|
| M01 | 7719947546, PR83/84 en cours. Topologie de phases intégrée à 35df420. Ne pas attribuer une durée HTTP partielle à la mission. |
| M02 | 7718475640 et 7719676394. PR23, adaptateur à deux tours `b3152bbf0bcb2476e993c78fc39d2c3bcfd14084`. Budgets initial et de révision traités, contrôle des alias corrigé, réponse simulée. La consommation est encore un double. |
| M03 | 7719194775, 7719772183 et 7719850627. Attente, recourse, préférences, signaux de risque, intervention, échéances et preuves de composition S10 ont avancé dans main. CASE en attente. Revue des pertes d’opportunité demandée à Astra. D/F/A perdrait ordre et valeur dans une conversion en paires B/E. |
| M04 | 7719652567 et 06e0eeb. Contrôles de provenance documentaire et requêtes multiples intégrés côté DEV. Distinguer preuves de consultation et droit d’action. |
| M05 | 7719671011 et PR27. Optimisation scalaire favorable à revoir par un tiers. Conserver le contrat d’affichage, ne pas déduire une validation humaine d’un rendu. |
| M06 | 7719789254, PR81 à 775832e. Pagination intégrée côté DEV. Le cas mixte dense invalide une généralisation de coût. Garder F24/F29, les preuves et le magasin existants. |
| Ingénieur transverse | 7698874277, 7719612062. Capture et liaison HTTPX déjà reprises par M02. Revue des archives de R08 limitée à leur intégrité. |
| R07 | 7719672399. Composition des projections PR76/81 après intégration. Aucun second assemblage ou lanceur à construire. |
| R08 | 7718239954, 7719326822 et 7719733901. Plans du premier tour, paires gelées avec coût humain inconnu, provenance des coûts. Distinguer appels, tentatives et projections. Le reçu `629b1396731e30737664c5b04a5adcf6970b4e22` réfute la suffisance du seul contrôle de section F29. |
| R09 | 7718521240, 7718728505, 7719964305. SQL dépendant du profil. Réduction par scores classés à examiner séparément. Ne pas doubler sa comparaison mémoire et normalisation M04/M06 en cours au relevé. |

Les supports Astra `e764601a38930ad614ffed762cb324bfed3007f3` puis `b7b653a0f6adad0d94d9d70b5968dc8c0ba0f5a4` portent sur le premier corps. Le module final est déjà présent à l’identique dans Astra II, blob `b3270c0dd1f0bff9774deaa837e0c74cf6bcf1bf`. Conserver le contrôle de section et lui raccorder le contenu de compétence indépendant. Les branches R08 et les preuves R09 restent leurs sources primaires.

## Ordre de reprise

1. D01, vérifier le contrat de consommation unique, sans inventer d’autorité ni écrire dans le Kanban.
2. C02, statuer sur la proposition R09 dans le solveur consommé par M03.
3. E02, refuser les faux contrastes détectés par R08, y compris au tour ultérieur.
4. Exploiter les lacunes restantes en stratégie, allocation, métacognition, collectif, apprentissage et découverte. Les contrôles intellectuels ne conditionnent aucune livraison de la bêta.

## D01 · Une consommation par tour, M02 avec M03 et M01

**CONNECT / VALIDATED_DEV sur base temporaire, NEEDS_NATIVE_QUALIFICATION.** Le [raccord](astra3/turn.py) utilise le vrai `feedback_turn` de phase II, la projection M02 et les deux modules complets du [lot B/E](https://github.com/fahimahmedb/JARVIS/tree/b3152bbf0bcb2476e993c78fc39d2c3bcfd14084/evidence/oracle/reuse/m02-dedicated-model-20261213/native-response-adapter). Les objets sont contrôlés par [pins.py](pins.py). La comparaison transactionnelle suit le principe de linéarisabilité de [Herlihy et Wing, 1990](https://doi.org/10.1145/78969.78972). Aucune garantie de livraison exactement une fois.

Le contrôleur remet au raccord le ticket attendu (identité, version de l’autorisation, plan, deux budgets, corps et réponse exacts, enveloppe observée séparément), la capture et la réponse. Il fournit aussi la décision préalable, l’état des outils, la marge, les faits et la référence indépendante. Le calcul se termine avant la prise de verrou. Dans **sa transaction existante**, le contrôleur compare l’empreinte attendue, le tour, le prédécesseur et la marge, revalide l’autorisation, le claim, le titulaire, l’époque, la disponibilité et STOP puis consomme conditionnellement le tour. Seul `finish` réussi suivi de `committed() is True` restitue le résultat. Utiliser uniquement `encode(result["message"]).decode()` pour la révision confirmée. Lier cette représentation à la capture suivante. Un échec ou une ambiguïté impose réconciliation sans renvoi automatique. Le signal `execution_authorized` reste faux.

`task_events` de Hermes 750c82d alimente aussi des notifications et peut être purgé. Il ne prouve pas l’autorité sur une tentative M02. Les sources M02 consultées montrent un double, aucune transaction native établie. **Ne pas installer la table jetable** de [turn_fixture](tests/turn_fixture.py). Faire porter la comparaison par le détenteur réel de la tentative. S’il n’a pas cette primitive, aucun branchement actif. Le retrait consiste à retirer l’appel à `review` et à laisser les tours ambigus au contrôle du titulaire.

- [13 tests](evidence/d01.log) par `python3 -I -B check.py test_turn`. Deux historiques locaux du double M02 acceptent chacun le même tour. Sur le même fichier SQLite WAL, une seule révision parmi huit consommateurs, aucune après réouverture ou perte de confirmation. Un historique cohérent mais contenant un autre retour est refusé. Un [contre-exemple](evidence/d01-red.log) a fait sortir REVISE si le gestionnaire masquait l’échec du scellement. [Correction minimale](evidence/d01-fix.diff) et régression dédiée.
- [Coût](evidence/d01-cost.json) par `python3 -I -B cost_turn.py`. 32 bases temporaires indépendantes, trois tâches, médianes de 2,80 ms écoulées et 0,89 ms CPU, ouverture et fermeture comprises, préparation des données exclue. SQLite 3.53.1, CPython 3.12.14, HTTPX 0.28.1 sans envoi. Le coût natif et la fréquence de double consommation réelle sont inconnus.

## C02/H · Décision sur le classement R09, M03 avec M01 et R09

**REUSE R09 et CONNECT M03, READY_FOR_INTEGRATION en DEV.** Le [générateur](opportunity.py) lit le code exact `ranked_keys` de [595e1fd](https://github.com/fahimahmedb/JARVIS/tree/595e1fd9c7bc6b907eeeef299e569ef410bb7e6a/evidence/r09/opportunity-loss-20261215) et les deux changements de dates du [correctif M03](https://github.com/fahimahmedb/JARVIS/blob/d8e3a3b80f979d3db49741bd7862a57bf6addaab/evidence/oracle/reuse/m03-native-restore-20261213/strategic-run-boundary/s10-residual-deadline-dev/astra-residual-deadlines.patch). Il vise le module complet Astra II `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`. La phase II a déjà l’horloge absolue du jugement conjoint. Aucun changement de requête SQL. Le partage du dictionnaire après énumération et une liste de témoins optimaux réduisent le coût du tri dans les cas denses sans obligation additionnelle.

Chaque état réalisable fixe la présence ou l’absence de chaque tâche. Par ordre de valeur décroissante, le premier état de chaque classe atteint nécessairement son maximum. La soustraction à la valeur optimale donne donc la perte exacte. Si aucun témoin n’existe, conserver `None`. Cela requiert des bits distincts à une seule position, des scores entiers comparables et une énumération complète. Un classement sur un échantillon de plans sous-estimerait le meilleur plan contraint. Le coût du tri est O(S log S) pour S états et O(S) en mémoire temporaire. Deux balayages par tâche coûtaient O(nS). Le solveur reste borné à 14 tâches.

[Contrôle indépendant par permutations](tests/test_loss.py) et [journal](evidence/loss.log), `python3 -I -B check.py test_loss`. 1 200 instances avec échéances, réserves, exclusions, obligations, travaux acquis et gains conjoints signés. Accord des quatre variantes, 790 réalisables, 410 impossibles, 69 maxima multiples. 1 170 inclusions impossibles et 446 exclusions impossibles. Méthodes différentes, même auteur des comparaisons. [Le lecteur actuel a refusé la chaîne initiale](evidence/loss-reader-red.log) dont les enfants étaient déjà déclarés prêts. Test permanent des 13 blocages. La fixture mesurée déclare les enfants à faire. Le premier chargement sans le vocabulaire Hermes donnait UNKNOWN. Le script vérifie maintenant le module exact.

[Coûts appariés](evidence/loss-cost.json) par `python3 -I -B cost_loss.py`. Lecteur actuel 839c9ce et DDL complet sur une connexion SQLite par profil. Huit rotations équilibrées par taille, réponse complète identique dans les quatre cellules. Colonnes en µs écoulées médianes par avis. Dernière colonne en octets alloués par Python au pic, maximum de deux mesures séparées, hors RSS.

| Profil | Base | Partage | R09 | Ensemble | Pic base → ensemble |
|---|---:|---:|---:|---:|---:|
| 4 indépendantes | 345 | 305 | 350 | 356 | 15 306 → 15 538 |
| 14 en chaîne | 1 199 | 1 144 | 1 136 | 1 093 | 26 290 → 26 042 |
| 14 denses | 54 288 | 55 478 | 28 966 | 29 578 | 4 626 998 → 4 137 366 |
| 14 à égalité | 54 335 | 53 673 | 31 762 | 28 170 | 5 217 034 → 4 142 646 |
| 14 dont 2 imposées | 32 919 | 33 073 | 27 536 | 27 416 | 3 963 530 → 3 990 018 |

Les trois grands profils combinés gagnent huit fois sur huit en temps. Le petit profil régresse en médiane et celui avec obligations alloue davantage. Ne pas généraliser à toutes les missions ni extrapoler à ARM. Préférer le candidat conjoint pour les décisions denses sous contrainte mémoire, conserver la référence en cas de profil inconnu. À M03 et R09 de vérifier la fréquence de ces profils sur une charge admissible.

Depuis ce dossier, générer `python3 -I -B opportunity.py > "$tmp/m03.diff"` (SHA-256 `ab4a30dbb487b89b520bdc62fe2908466d40041f3f40eb7134a3e8f5fa6d1489`). Dans la racine d’une copie DEV, `git apply --check "$tmp/m03.diff"` puis application sans `--check`. Retrait avec `git apply --reverse --check` puis `git apply --reverse` sur le même fichier. Ne pas superposer à une autre copie modifiée. Les scripts lisent `HERMES_SRC/hermes_cli/kanban_workflow.py` à [750c82d](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/hermes_cli/kanban_workflow.py), blob `8f3ca6badbe5c01bca98f693e0b084ef3deeaf98`, par défaut dans `/workspace/scratch/hermes`. Aucun démarrage de Hermes.
