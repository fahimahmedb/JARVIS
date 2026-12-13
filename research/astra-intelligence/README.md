# ASTRA · Livraison technique pour M01 à M06

**13 décembre 2026 · DEV isolé · Base [2ba2f9be47da8c557e71390984d9c3c3ffc5f2ab](https://github.com/fahimahmedb/JARVIS/commit/2ba2f9be47da8c557e71390984d9c3c3ffc5f2ab)**

**Décision à prendre en premier.** La première mission documentaire utilise-t-elle `inspect_receipt`, directement ou via `verify_find_receipt` ? Si oui, M04 et M06 peuvent évaluer ensemble la convention de lignes avant de comparer l’effet de F29. Sinon, transférer uniquement les deux contre-exemples sur le lecteur effectivement utilisé. Si les deux passent déjà, conserver les tests et écarter la correction.

Ce dossier est autonome et ne s’importe pas au démarrage. Aucun prérequis supplémentaire pour la bêta. Les décisions de raccordement, de qualification et d’activation restent indépendantes. Les mesures de temps des prototypes proviennent de Linux x86_64. Les coûts natifs ARM, les gains de Qwen, l’apprentissage et les niveaux N4/N5 restent inconnus.

| Accès direct | Exploitable immédiatement hors ligne | À qualifier séparément |
|---|---|---|
| [M01](#m01) • coût | Calcul du rendement, comparaison appariée, vérification des exports | Coût complet et temps humain à qualité comparable |
| [M02](#m02) • raisonnement | Test du diagnostic sur objectif périmé, référence exacte | B contre E avec une révision au plus |
| [M03](#m03) • stratégie | Calcul de valeur d’une observation sur petite table déclarée | Choix réel des hypothèses et du critère de décision |
| [M04](#m04) • documents | Huit cas de transfert, contrat `find` testé sur la projection de PR 24 | Transport autorisé, requête libre et coût réel |
| [M05](#m05) • restitution | Exemple de vue D04, contre-exemples pour C22/C23 | Lecture sans écriture sur source admise et essai sur appareil |
| [M06](#m06) • preuve et compétence | Deux diffs réversibles, régression reproduite, cas de transfert | Convention de ligne, affichage, F29 puis transfert et restauration |

## Vérifier en une commande

Depuis **la racine d’une copie locale de cette branche de recherche**, sur Linux avec Git et Python 3.12 standard, dépôt complet aux fins du rejeu. Aucun téléchargement, clé, service ou modèle requis. Les comparaisons portent sur des fichiers épinglés. `verify.py` utilise uniquement des copies temporaires pour les patches et les dépôts Git synthétiques.

```sh
python3 -I -B research/astra-intelligence/verify.py --source .
```

Ce contrôle couvre l’étude, les exemples, les modules complets M01/M04/M06 de la base, le code M02 et les deux diffs. **Deux échecs précis sont attendus sur l’original**. La commande échoue si un autre résultat apparaît. L’absence de la projection optionnelle de PR 24 donne `M04 PR24 SKIP`.

| Besoin | Commande depuis la racine |
|---|---|
| Livrable seul sans sources du dépôt | `python3 -I -B research/astra-intelligence/verify.py`. Les suites du dépôt et l’application des diffs sont alors ignorées explicitement. |
| Lire les entrées et sorties synthétiques | `python3 -I -B research/astra-intelligence/examples.py` |
| Contrôler tous les fichiers livrés | `(cd research/astra-intelligence && sha256sum -c SHA256SUMS)` |
| Comparer le diff à la cible sans l’appliquer | `git apply --check --whitespace=error-all research/astra-intelligence/patches/receipt-tests.diff research/astra-intelligence/patches/receipt.diff` |

**Option M04.** Si l’objet de [PR 24](https://github.com/fahimahmedb/JARVIS/pull/24) est déjà disponible localement, ce contrôle supplémentaire vérifie les sorties sérialisées de sa projection. Il ne change pas de branche. Un objet absent laisse ce seul test en attente. Aucun accès à une machine du projet n’est nécessaire.

```sh
(
  set -eu
  tmp=$(mktemp -d)
  trap 'rm -f "$tmp/hermes_document.py" && rmdir "$tmp"' EXIT
  GIT_NO_LAZY_FETCH=1 git show 8480f771924b92b7b098ba5fe3086d753c7c2e64:jarvis/hermes_document.py > "$tmp/hermes_document.py"
  python3 -I -B research/astra-intelligence/verify.py --source . --m04 "$tmp/hermes_document.py"
)
```

[Journal de vérification](evidence/verification.log) · [Comparaison des versions](evidence/delivery.json) · [Exemples calculés](evidence/examples.json) · [Résultats détaillés](evidence/replay.json). Une divergence d’empreinte demande de comparer l’entrée concernée. Ne pas modifier une empreinte pour obtenir un succès. Plusieurs branches de jalon n’ont pas le calculateur M01 de cette base. Utiliser la copie de recherche pour le rejeu complet.

## M01

**Mesurer le coût par mission résolue.** Réutiliser [le calculateur M01](../../tools/m01_mission_timing.py), [les ressources](../../tools/m01_resource_report.py) et [le contrôle du contexte](../../tools/m01_context_fixture.py). [`mission_fields`](examples.py) extrait les champs communs d’un rapport M01 complet. [`Trial` et `summarize`](prototypes/paired.py) ne pilotent aucune exécution.

- **Raccord.** Joindre chaque rapport de mission à son identifiant gelé, sa mission mère, son bras, sa position, ses plafonds, l’état initial du cache, la preuve du rendu et le verdict indépendant. Les compteurs de tokens sont dans l’ordre frais, en cache, générés. `calls` compte ici les requêtes HTTP enregistrées. Intégrer le temps humain mesuré. Une mission partielle reste dans le plan à réconcilier. Ne jamais fabriquer le temps humain ou un résultat avec zéro.
- **Preuve.** Le rapport historique donne 307,798 s, dont 160,698 s de copie et 84,984 s pour deux requêtes. Le résultat métier reste inconnu. Sur la simulation séparée, la différence de succès passe de +1/3 par paire à −1/3 par mission mère. [Tests de mesure](tests/test_dev.py) et section « Analyse et incertitude » des [expériences](EXPERIMENTS.md).
- **Hypothèse et coût.** Éviter de retenir une variante plus lente sans gain utile. Aucun appel de modèle pour l’analyse. Par défaut 4 000 rééchantillonnages de groupes, jusqu’à 2 000 paires par appel. Coût proportionnel au produit des tirages et du nombre de groupes pour cette étape. Les répétitions ne sont pas indépendantes.
- **Dépendances et repli.** M02 et M06 fournissent l’intervention observée, M03 les gardes identiques, M04 les preuves, M05 le temps de supervision. En cas de défaut de comparabilité, conserver les relevés M01 et suspendre le classement. Les violations restent bloquantes pour toute prétention de succès admissible.

## M02

**Garder le diagnostic attaché à la bonne décision.** [Projection exacte](fixtures/m02-feedback-7678932841.py.txt) du [commentaire 7678932841](https://github.com/fahimahmedb/JARVIS/pull/23#issuecomment-7678932841), 1 269 octets. [Contrôle de version](prototypes/feedback.py) et [test contradictoire](tests/feedback.py). Le fichier texte reste une entrée DEV dont le SHA-256 est vérifié avant tout appel.

- **Raccord.** Côté évaluateur uniquement, établir `(seal(rows, budget, version), optimum_indépendant)` au moment du calcul de référence. Transmettre cette référence gelée à `assess` avec les faits actuels et le plan proposé. Ne jamais recalculer la signature d’un vieil optimum avec le nouveau budget. Si le harnais lie déjà correctement les deux, reprendre uniquement le test. Ne transmettre ni optimum ni plan gagnant au modèle.
- **Preuve et limite.** 32 références croisées refusées par UNKNOWN et 32 cas de même périmètre inchangés. Une mauvaise valeur associée à la bonne identité demeure acceptée. Une vérification indépendante de la valeur reste indispensable. Aucun incident réel de production n’est déduit du mauvais raccord simulé.
- **Essai et coût.** Environ 0,872 ms par empreinte sur le graphe dense de 64 tâches testé. Comparer à nombre de tours et plafonds identiques B avec retour binaire et E avec codes de diagnostic. Une révision au maximum par bras après erreur réparable. Gain visé en erreurs corrigées nettes et temps humain. Mesurer aussi les régressions et les refus.
- **Dépendances et repli.** Plafonds M01, admission M03, faits M04, compétence M06 constante. Conserver B sans avantage net. Le [contre-exemple de PR 23](https://github.com/fahimahmedb/JARVIS/pull/23#issuecomment-7679781339) concerne le démarrage concurrent de C2. Le [nouveau candidat à usage unique](https://github.com/fahimahmedb/JARVIS/blob/21635faefea59fbbbc2acf647ecfa38e48c311e2/evidence/oracle/reuse/m02-dedicated-model-20261213/OWNER_SUPPORT_ONE_SHOT_AUTHORITY_20261213.md) est une proposition distincte de l’admission C2. Aucun contournement ni lancement C2 ne fait partie de ce lot.

## M03

**Décider si une preuve mérite d’être recherchée.** [`advise`](prototypes/information.py), [exemples](tests/vectors.py), [oracle par énumération](tests/information_oracle.py) et [sensibilité](evidence/sensitivity.json). Raccord prospectif aux [règles S01–S03 et S08–S10](../../docs/oracle/m03/03_SFD.md).

- **Raccord.** Fournir options × scénarios, gains, observations possibles et coûts dans la même unité de décision, budget disponible et réserve. Le maximin doit être une préférence explicite. L’appelant vérifie les faits et l’autorité. `advise` rend un avis sans droit d’exécution. Conserver les ex æquo. Invalider les choix dépendants quand l’objectif ou les preuves changent.
- **Preuve.** Sur 3 720 configurations DEV issues de 1 240 tables, la valeur à deux observations concorde avec l’énumération indépendante. Dans le cas construit de complémentarité, la garantie passe de 4 à 8 uniquement avec deux signaux fiables. Ce résultat dépend des hypothèses. Il ne dit rien de la fréquence de tels cas en usage réel.
- **Coût et risque.** 13,16 µs par petite table en médiane des passes, environ 0,56 ms sur le témoin de 12 actions, 12 mondes et 6 signaux. Deux lectures éventuelles au plus, dont le coût réel est inconnu. Une dépendance entre observations non représentée peut invalider l’avis.
- **Dépendances et repli.** M02 formalise l’objectif, M04 établit les faits, M01 chiffre les coûts et M05 expose les alternatives. Si ces entrées manquent, garder le jugement qualitatif et respecter STOP. Aucun nouveau gestionnaire de tâches. [R3c](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7679569017) rapporte une composition DEV sans modèle, sans admission de projet réel.

## M04

**Séparer la recherche de la compréhension.** [`document_matches`](../../jarvis/memory.py), [projection de PR 24](https://github.com/fahimahmedb/JARVIS/blob/8480f771924b92b7b098ba5fe3086d753c7c2e64/jarvis/hermes_document.py), [test de compatibilité](tests/compat_m04.py) et [D01–D08](evidence/transfer-dev.json).

- **Raccord.** Pour une seule requête `find`, conserver exactement la réponse visible. Fournir au vérificateur M06 cette réponse et les pages complètes contrôlées séparément. Ne pas substituer le contexte du contrôleur à l’extrait vu par le modèle. Le test optionnel utilise un vrai dépôt Git synthétique local, la projection PR 24 et sa sérialisation, sans transport distant, registre Hermes ou secret.
- **Preuve.** D07/D08 donnent le même extrait pour « A-9 ». La requête « décision définitive » distingue les deux cas. Les citations cachées et inversées sont refusées. Sur chaque version du lecteur, les deux charges `find_many` sont refusées par le vérificateur mono-requête avec `FIND_RESULT_MISMATCH`. Cette incompatibilité est attendue. Ne pas convertir silencieusement le lot en résultat simple.
- **Coût et risque.** Une recherche par condition, zéro génération ici. La position du premier terme peut masquer la décision, même avec zéro ligne omise. Les tokens et la durée de transport sont inconnus. Le [terminal ARM](https://github.com/fahimahmedb/JARVIS/blob/19255785517fb8d3570d0c003858d05a42a149ee/evidence/oracle/m04/relay-r3c-document-20261213/native-red-terminal.log) et le [témoin local avec double](https://github.com/fahimahmedb/JARVIS/blob/19255785517fb8d3570d0c003858d05a42a149ee/evidence/oracle/m04/relay-r3c-document-20261213/projection-local.log) sont de portées différentes. Le [reçu R3c plus récent](https://github.com/fahimahmedb/JARVIS/blob/4f00d17002a88a3872361ac46858f7ca7a68f4bc/evidence/oracle/m04/relay-r3c-document-20261213/RECEIPT.md) rapporte une projection native réussie sur ARM avec transport simulé. Cet acquis reste distinct de l’accès GitHub effectif et des essais Astra.
- **Qualification et repli.** Avec les mêmes droits M03 et coûts M01, comparer d’abord des vues imposées, puis laisser choisir une requête à budget identique. Mesurer séparément la présence du fait et sa bonne interprétation. M02/M06 gardent la procédure constante sauf dans l’essai F29. Conserver `find` simple et l’abstention si l’information manque.

## M05

**Restituer le résultat sans surévaluer la preuve.** [Contrat R03, R19–20, C22–23](../../docs/lot-09/05_M05_IPHONE_CONTRAT.md), [exemple D04](evidence/examples.json), [cas négatif U+2028](evidence/replay.json) et [fiche de transmission](HANDOFF.md). Le JSON d’exemple est une fixture, pas une nouvelle API.

- **Raccord.** Dans la vue existante, rendre inertes les extraits autorisés, afficher identité, version, statut rapporté, incertitude et prochaine preuve. Sur D04, le lanceur s’est terminé, le traitement enfant a échoué avant contrôle et le verdict demeure UNKNOWN. Sur U+2028, vérifier visuellement que la négation n’est jamais coupée. Si une vue tronque le sens, ne pas afficher de conclusion positive.
- **Preuve et risque.** La fixture D04 est reconstruite depuis les extraits M04 vérifiés. Aucun rendu iPhone n’a été testé ici. Les reçus M05 de [lecture stricte](https://github.com/fahimahmedb/JARVIS/blob/de1231e0253b71c12f5e8622319b9c2b966a1aaf/evidence/lot-09/m05-native-terminal-boundary-20261213/READONLY_BROWSE_RECEIPT.md) et de [lecture SQLite](https://github.com/fahimahmedb/JARVIS/blob/de1231e0253b71c12f5e8622319b9c2b966a1aaf/evidence/lot-09/m05-native-terminal-boundary-20261213/KANBAN_READONLY_RECEIPT.md) excluent de présumer l’absence d’écriture à partir d’un simple mode lecture seule.
- **Qualification et coût.** Réutiliser une source initialisée et admise, sans réparation automatique. Une projection locale sans inférence. Temps de rendu, compréhension et corrections à mesurer sur appareil. M03 garde l’autorité, M04/M06 fournissent les extraits, M01 mesure la supervision. Si la lecture sans effet n’est pas établie, afficher la source indisponible. Aucun nouveau terminal, canal ou service.

## M06

**1. Préserver la négation et l’unicité.** [Diff de tests](patches/receipt-tests.diff) puis [diff du lecteur](patches/receipt.diff). Cible unique [`tools/m06_l10_receipt_dev.py`](../../tools/m06_l10_receipt_dev.py), blob `457b1c8c70240cc6608a1c1221e63dd31f8b8165`. Le correctif reproduit [`quote_context`](prototypes/receipt.py) dans le module cible sans dépendre de ce répertoire de recherche.

- **Raccord minimal après décision du titulaire.** Dans une copie DEV jetable à la bonne version, contrôler les deux diffs, appliquer uniquement le diff de tests puis exécuter `python3 -I -B tools/test_m06_l10_receipt_lines_dev.py`. Les échecs attendus sont `test_negation` et `test_overlap`. Appliquer ensuite le diff du lecteur et relancer ce fichier. `verify.py --source .` automatise cette séquence depuis la base intacte et ajoute les deux suites historiques. Les fichiers d’origine sont rétablis dans la copie par application inverse, code puis tests. Aucun fichier actif à modifier pour reproduire.
- **Preuve.** 5/5 nouveaux tests après correction, suites existantes 18/18 et 10/10 avant et après. Le blob corrigé doit être `c6dad37397d7aa2853b3b05822baff6bb5d619f8`. Sur les mêmes 27 cas par voie, 13 écarts au contrat LF proposé puis zéro. Sur 1 008 couples courts, 32 puis zéro. Les cas adverses ne mesurent pas la fréquence du défaut.
- **Coût et risque.** Environ 0,348 ms sur 1 040 023 octets pour la fonction seule. Contrôle du second départ possible, même chevauchant, et ligne LF limitée à 4 096 octets. Les anciens formats séparés par CR ou U+2029 peuvent fusionner deux paragraphes et augmenter les refus. Une négation sur la ligne précédente reste hors champ. Confirmer la convention avec M04 et le rendu avec M05. En cas de désaccord, écarter ce diff.

**2. Évaluer F29 sans dupliquer la compétence.** [Réutiliser le candidat de PR 28](https://github.com/fahimahmedb/JARVIS/blob/8cdef1e3fff8317077a5b617c76e78245e83dfc8/evidence/m06/relay-coverage-reuse-dev-20261213/receipt-skill-native-candidate/SKILL.md), blob `486d74b7c5712d8c886bd9a8dfe87f3d5599a795`, 2 023 octets. [Rendu sur extraits](https://github.com/fahimahmedb/JARVIS/blob/8cdef1e3fff8317077a5b617c76e78245e83dfc8/evidence/m06/relay-coverage-reuse-dev-20261213/F29_EXACT_CANDIDATE_RENDER_LOCAL.log). Aucun second paquet ici.

- **Essai futur.** M02 compare B outillé à B avec F29, dans deux sessions neuves, même outil M04, mêmes contrôles et mêmes plafonds M01/M03. Tracer le contenu effectivement rendu, comparer un reçu positif et son contraire, puis les [huit cas DEV](tests/transfer.py) et le retour à B sans rappel résiduel. Retirer les réponses attendues du contexte du modèle. La restauration reste du ressort du mécanisme existant.
- **Limite.** Aucun gain d’apprentissage mesuré. L’hypothèse est une meilleure sélection de preuve sans refus excessif. Coût effectif des tokens, latence, interférence et stabilité inconnus. Si la procédure ne fait pas mieux qu’une instruction courte de même coût, conserver la solution simple.

## PARK

| Piste suspendue | Motif et condition de réexamen |
|---|---|
| Présélection `screen` | 227/240 approfondissements évités, mais 14,67 µs contre 13,16 µs pour le calcul direct à deux niveaux. Revoir si la taille des tables change. |
| Débats automatiques, migration, calcul systématique supplémentaire | Pas de bénéfice local démontré à coût complet. Réexaminer sur échecs persistants avec référence forte et ressources vérifiées. |
| Adaptation de `find_many` au vérificateur simple | Format distinct et garde mono-requête. Revoir seulement si le besoin d’un lot est établi et son contrat validé. |
| Nouvelle file, copie de F29, nouveau harnais TI, exécution de C2 par Astra | Hors périmètre. Les titulaires disposent déjà des surfaces appropriées. |

## Inventaire et traçabilité

- **Étude originale.** [Synthèse PDF](Synthese-Astra.pdf), [synthèse initiale](ETUDE.md), [état historique](EXISTANT.md), [neuf axes](RESEARCH.md), [27 références principales et travaux contradictoires](SOURCES.md), [mécanismes et contre-exemples](MECHANISMS.md), [expériences INT/TI](EXPERIMENTS.md), [transmissions initiales](HANDOFF.md). Les mentions de non-publication dans l’étude décrivent la phase antérieure.
- **Code et tests.** [Quatre prototypes](prototypes/), [tests et oracles](tests/), [mesures](measure.py), [sensibilité](sensitivity.py), [rejeu](replay.py), [vérification](verify.py), [exemples](examples.py), [entrée M02](fixtures/) et [deux patches](patches/).
- **Preuves.** [Manifeste SHA-256 de livraison](SHA256SUMS), [manifeste initial](evidence/study.sha256), [73 vérifications Git](evidence/github.json), [clôture de l’étude](evidence/closing.json), [réconciliation de livraison](evidence/delivery.json), [journal de reproduction](evidence/verification.log) et [données de mesure](evidence/). L’ancien `README.md` est conservé octet pour octet comme `ETUDE.md`. L’ancien `SHA256SUMS` est conservé comme `evidence/study.sha256`. Tous les autres fichiers d’origine gardent leurs noms et leurs octets.

Le relevé de livraison compare les fichiers consommés aux arbres de leurs branches respectives. Sur 73 enregistrements, seul l’ancien `AGENTS.md` de départ est remplacé par la version déjà relue. Les suites de M06 et la cible du diff sont identiques sur les branches opérationnelles contrôlées. La projection additionnelle de PR 24 est testée à part. Les commentaires de coordination décrivent des événements datés. Ils ne constituent pas une observation actuelle des hôtes.
