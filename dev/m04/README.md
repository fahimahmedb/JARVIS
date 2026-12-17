# M04 | Décider si plusieurs documents contiennent vraiment le même terme

**Nouveau parcours utilisable sans modèle, service ni GitHub distant.** Le [pilote manuel existant](../../jarvis/owner_document.py) accepte maintenant `--minimum-contents N` sur checkout local ou capture figée. Pour chaque expression `--find`, il dénombre des **contenus distincts** et donne les références exactes à relire. Deux copies identiques comptent pour un seul contenu. Une mention, même répétée dans deux contenus, ne prouve ni le sens de la phrase ni l'indépendance des sources.

## Poser les bonnes questions à chaque pièce

```sh
python3 -B -S -m dev.m04.run_dossier
```

[Dossier ciblé, comparaisons et preuve](DOSSIER.md). Le nouveau pilote choisit avant la lecture des termes différents par document et affiche ce qui demeure non recherché. Sur le banc DEV, Astra aide à repérer une seule observation utile ; une demande dépendante attend toujours le résultat revu. La demande figée initiale ci-dessous reste inchangée.

## Reprendre la même demande sans ressaisir la sélection

```sh
python3 -B -S -m dev.m04.run_plan
```

[Demande hors ligne figée et reçu](PLAN.md) : le SHA‑256 attendu de la demande vérifie son périmètre avant la lecture. Le reçu ne contient pas les extraits. Voir aussi la [relecture M04 de l’observation supplémentaire M02](M02-CROSS-CHECK.md), dont le résultat ne modifie aucun reçu initial.

## Lire un résultat en français

```sh
python3 -B -S -m dev.m04.owner_scenario
```

Cette démonstration temporaire présente les deux libellés divergents et leurs lignes dans sept pièces fictives. [Mode d’emploi de `--compare-fr`, preuve et cycle M03 → M04 → M06 → M05](SCENARIO.md). Pour une sélection autorisée, `--compare-fr` s’ajoute à `--minimum-contents` et compare les deux premiers `--find` sans décider à la majorité.

## Essayer la commande hors ligne

Sur cette branche, à la racine du dépôt, ces tests appellent le véritable point d'entrée dans un Git synthétique temporaire. Pas d'installation ni de jeton :

```sh
python3 -B -S -m unittest discover -s tests -p test_m04_findings.py -v
```

[Cas reproductible](../../tests/test_m04_findings.py) : `decision.md`, `copie.md` et `preuve.txt`. Les deux premiers ont exactement les mêmes octets. Avec `--find Lecture --find Déploiement --minimum-contents 2` :

| Terme | Chemins correspondants | Contenus distincts | Réponse |
| --- | ---: | ---: | --- |
| Lecture | 3 | 2 | `MET` : seuil littéral atteint. |
| Déploiement | 2 | 1 | `BELOW` : la copie ne constitue pas un deuxième contenu. La ligne 2 dit précisément « Déploiement : non ». |

Sur une sélection de confiance déjà autorisée, ajouter `--minimum-contents 2` à l'invocation `python3 -m jarvis.owner_document` habituelle avec `--repo-root` ou `--capture`, le commit, les couples chemin/blob exacts et au moins un `--find`. La réponse JSON ajoute `literal_brief` sans modifier les observations de départ. Le champ `summary_fr` explique le résultat ; `references` conserve les chemins positifs, les blobs, les SHA‑256, les lignes LF montrées et le nombre omis. Les extraits et coordonnées restent sous `sources`. Une capture ne décrit pas nécessairement le présent. Aucune option nouvelle sur le pilote live : la combinaison avec `--github-live` est refusée avant le lecteur. Sans l'option, la sortie habituelle est conservée. L'archive locale historique du Mac n'est pas modifiée.

## API de mission relue

Le [même calcul](../../jarvis/m04_findings.py) fonctionne sur la composition DEV ci-dessous, après revue M06. Le contrôleur fournit trois références détenues indépendamment du paquet. Ne pas les déduire d'un résultat soumis à réconciliation.

```python
from jarvis.m04_findings import reviewed_brief

report = reviewed_brief(
    packet, receipt, minimum_contents=2,
    expected_review_sha256=review_digest_retained_by_controller,
    expected_profiled_fence=binding_event["profiled_fence_sha256"],
    expected_attempt_id=controller_attempt_id,
)
```

Une expression non demandée sur un chemin n'est **jamais** marquée absente sur ce chemin. Le nombre minimum vaut le nombre de contenus distincts avec correspondance observée. Le maximum ajoute seulement les contenus dont aucune copie n'a été interrogée pour l'expression. Entre les bornes, le verdict reste `UNKNOWN`. Quand aucune expression n'est demandée, la liste des décisions reste vide. La citation M06 éventuelle appartient au chemin, pas à chacun des littéraux. Ni l'intégrité de l'avis ni la synthèse ne démontrent une autorité actuelle : M03 doit contrôler tentative, STOP et version à l'usage, puis traiter lui-même toute persistance ou fin.

**Résultats :** [journal](SERVICE.log). RED ciblé sur la base sans l'option, puis 5 tests de la nouvelle option, 8 tests existants du pilote hors ligne et 5 tests de [composition](test_m04_service_findings.py) en plus des 9 du premier module. Pour ces 5 derniers, compléter la copie exacte ci-dessous par les fichiers [`m06_review.py`](https://github.com/fahimahmedb/JARVIS/blob/935578c49c64e07c9db7bff011ea911e77912f7f/jarvis/m06_review.py), [`dashboard.py`](https://github.com/fahimahmedb/JARVIS/blob/77a193d5800c20c5fa6354955ce5fc56cec89b55/jarvis/dashboard.py) et `jarvis/m04_findings.py`, conserver les outils de citation et leurs références de la base, et placer le test de composition à côté du témoin de profil. Même environnement Git local que ci-dessous, cible `-m unittest -v test_m04_service_findings`. Il vérifie le passage d'un Git synthétique sous un bail individuel au calcul puis au rendu d'un seul chemin, sans nouvelle lecture. L'identifiant de tentative de ce test est éphémère. Ce test n'atteste pas une fermeture de la tâche, sa persistance authentifiée, un iPhone réel, une exécution Hermes–Qwen ni une mission sur un projet de production.

## Composant de lecture profilée en DEV

Le module [`jarvis.m04_mission`](../../jarvis/m04_mission.py) remplace trois scripts de preuve par une API appelable. Il ne consulte pas de projet réel et ne crée ni bail ni tâche. Il distingue **document non interrogé**, **littéral absent** et **extraits de correspondances**. Les pages sont contrôlées avant les recherches. Le calcul refuse une demande trop grande au lieu de la tronquer ou de multiplier les groupes.

## Contrat du contrôleur

Le contrôleur M03 vérifie l'autorisation DEV, le projet, le SHA, les sources et le plan, prépare puis prend au plus un bail et le lie. Il appelle `query_plan` puis `observation_plan` lors de la préparation. Il fournit séparément le condensat de l'événement persisté ; ne pas le récupérer depuis le résultat à contrôler.

```python
from jarvis import m04_mission as m04

packet = m04.consume_profiled(
    bound, authorization, project=project, task_id=task_id,
    expected_profiled_fence=binding_event["profiled_fence_sha256"],
    reader=memory.read_document,
)
handoff, wires = m04.review_inputs(packet)
# M06 reçoit aussi les sources, la tentative et le témoin courant, indépendants du paquet.
# M05 ne demande qu'un chemin explicite dans le périmètre de la même tentative.
selection = dict(project=project, task_id=task_id, commit=commit, path=path,
                 profiled_fence_sha256=binding_event["profiled_fence_sha256"])
preview = m04.select_current_projection(
    packet, bound, authorization, selection=selection,
    expected_profiled_fence=binding_event["profiled_fence_sha256"],
)
```

`review_inputs` détache une copie des métadonnées et les octets UTF‑8 originaux par chemin. `select_current_projection` retourne la chaîne originale sans la réécrire, ou `NOT_REQUESTED` et `None`. Ce sont des contrôles de structure et de contexte sur un paquet du producteur, pas une authentification des données ni une citation M06. Le lecteur ne voit pas un agrégat de documents à la place du flux R3. Aucun statut de tâche ne doit être inféré. Le contrôleur reste seul responsable de la fraîcheur, de la persistance et des éventuelles décisions de fin. Ne pas relancer une action ambiguë.

## Test Git et SQLite, entièrement local

Base du dépôt : `f4c015a33d55eaba33e0dae5d721d2738740f29a`. Cette base ne fournit pas le contrôleur D04. Sans lui, le module sait détacher un paquet pour revue mais refuse d'acquérir la moindre source : `M04_PROFILED_CONTROLLER_REQUIRED`.

Pour tester avec les composants exacts, dans une **copie DEV isolée** de [l'assemblage M03](https://github.com/fahimahmedb/JARVIS/blob/e73eb162226d07c40111c6db275ae07dc0b12c42/evidence/dot/m03-fair-claim-20261217/ASSEMBLY.md), placer le nouveau module sous `jarvis/m04_mission.py`, [le test](test_m04_profiled_service.py), `test_supervisor.py` et `test_document_bundle_fixture.py` à la racine de la copie. Le contrôleur historique résout encore `import preflight_m04` : dans la copie uniquement, fournir un fichier `preflight_m04.py` contenant `from jarvis.m04_mission import PROFILE, query_plan, observation_plan`. Les neuf objets vérifiés de l'assemblage sont :

```text
06c80617c2ee1d2de9c1f59bbc0122cf47b5bf53  jarvis/core.py
c96bd43fce9ea9127fceeff18bc77f6eeb53315d  jarvis/supervisor.py
471a79d989c14c1114922d9b393d09ec4a50388e  jarvis/document_bundle_fixture.py
0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51  jarvis/__init__.py
7bb5dae15b35432b3efdf552f57cdeb5cb0722b4  jarvis/model.py
74fe8113f3512d58450d3342d33ed8cdaebd8d56  jarvis/memory.py
0fb21b03a364f84774ef4c25f3697fefb11547b9  jarvis/hermes_document.py
5113c36aaec67afd23169413f7a253ce60b92566  test_supervisor.py
f07424feb1f1db98993995208dfc891149003010  test_document_bundle_fixture.py
```

```sh
env -i HOME="$PWD" TMPDIR="$PWD" PATH=/usr/local/bin:/usr/bin:/bin \
  GIT_CONFIG_NOSYSTEM=1 \
  GIT_CONFIG_GLOBAL=/dev/null \
  GIT_CONFIG_COUNT=2 \
  GIT_CONFIG_KEY_0=core.hooksPath \
  GIT_CONFIG_VALUE_0=/dev/null \
  GIT_CONFIG_KEY_1=protocol.allow \
  GIT_CONFIG_VALUE_1=never \
  GIT_TERMINAL_PROMPT=0 LC_ALL=C \
  GIT_AUTHOR_DATE=2000-01-01T00:00:00+00:00 \
  GIT_COMMITTER_DATE=2000-01-01T00:00:00+00:00 "$(command -v python3)" -S -B -m unittest -v test_m04_profiled_service
```

**Résultat observé**, CPython 3.12.16 : 9/9. Une exécution complémentaire du cas nominal a produit le même SHA‑256 de métadonnées compactes (`22bcf0dc5b624a5272486cfdf2a1e4b68b0d0bbfa5fd08b0992f474ddf1d5e76`) et les trois flux attendus de la [remise précédente](https://github.com/fahimahmedb/JARVIS/blob/a980fc0b2d982abbfb48cc381da2079454166790/evidence/dot/m04-provenance-continuation-20261217/profiled-handoff.json). Le Git de fixture est à `98c75a6fc237ce70d589f29ca2c8e6904d03697b`, ce n'est pas le SHA du dépôt de développement. Un essai manuel auxiliaire sans l'initialisation du helper M03 a d'abord échoué (`NameError: candidate`) ; avec `setUpModule()` comme le fait unittest, il a réussi. Le test vérifie l'unicité de transfert, le refus après changement d'objectif et les refus entre deux documents de même blob. Pas de modèle ni de revue fraîche prouvés par ces neuf cas.
