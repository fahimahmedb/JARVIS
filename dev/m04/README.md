# M04 | Mission documentaire profilée en DEV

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
