# M06 · Vérifier que la demande manuelle et la copie répondent à la même question

**Pourquoi :** retrouver les mêmes quatre totaux ne suffit pas. Dans la [demande M04 figée](https://github.com/fahimahmedb/JARVIS/blob/0aa4a0ac126fe08a767508fb2ff368b5562ac0b2/dev/m04/PLAN.md), chaque chemin et chaque libellé sont fixés avant lecture. Dans le [service M03](https://github.com/fahimahmedb/JARVIS/blob/372bf191360f171703d4cae08b22d6dcaf26e5cf/evidence/dot/m03-service-20261217/RECEIPT.md), les recherches peuvent être différentes pour chaque pièce. Ces deux demandes ont des formats et des états de revue différents.

[La vérification](compare_frozen.py) emploie une seule version des sept documents fictifs pour les deux voies. L’inspection M04 exige l’empreinte de demande publiée séparément. Après disparition du dépôt et du cache de la démo, le lecteur M06 compare la sauvegarde, les pièces retenues et les références conservées hors de celle-ci. Le contrôle reconstruit alors la forme D04 de la demande à partir de la sélection manuelle : même objectif, même ordre, mêmes blobs et mêmes termes par pièce. Il compare le périmètre, la partition des chemins, le seuil, les bornes, les références et les numéros de lignes LF, en maintenant les différences de statut.

**Résultat observé :** [33 fichiers vérifiés avant et après](frozen.log). Demande `b13d3813…`, résultat manuel `5f19b552…` : les deux empreintes correspondent exactement à celles publiées par M04. Les intervalles sont 4–4, 3–3, 0–0 et 7–7. Déplacer une référence d’une ligne tout en gardant les quatre comptes ou changer la tentative suffit à interrompre la comparaison. Ces deux contre-exemples portent sur la dernière étape de rapprochement, après le contrôle de copie. Aucun fichier du dépôt réel n’a servi de donnée documentaire.

La voie manuelle reste `NO_INDEPENDENT_REVIEW` ; la voie du service reste `DEV_TEXT_REVIEWED`. Le code de comparaison de M04 est commun aux deux voies. Le [recomptage M06](../../jarvis/m06_archive.py) sur les octets est séparé. Ce n’est ni une double expertise sémantique ni un mécanisme d’admission dans le service réel.

## Reproduire en DEV

Dans une copie isolée du candidat M03 `372bf191360f171703d4cae08b22d6dcaf26e5cf`, utiliser aux mêmes chemins :

- de M04 [0aa4a0ac](https://github.com/fahimahmedb/JARVIS/tree/0aa4a0ac126fe08a767508fb2ff368b5562ac0b2) : `dev/m04/owner_scenario.py`, `dev/m04/run_plan.py`, `jarvis/m04_comparison.py`, `jarvis/m04_plan.py`, `jarvis/owner_document.py` et sa dépendance d’import `jarvis/github_document.py` ;
- de la présente version M06 : `jarvis/m06_archive.py`, `dev/m06/recover_example.py` et `dev/m06/compare_frozen.py`.

[Inventaire de la composition](frozen-pins.json). Depuis sa racine :

```sh
python3 -B -S -m dev.m06.compare_frozen
```

Pas d’argument libre, ni de lecteur GitHub actif : seul le mode `LOCAL_MAIN_ONLY` de la fixture est employé. L’exécution de contrôle interdit les sockets et n’autorise que Git local comme sous-processus. Aucune activation, lecture sur une machine réelle du projet, décision d’autorité ou modification de registre. Cette comparaison supplémentaire ne modifie pas [le lanceur initial](OFFLINE.md). Retour arrière : ne pas adopter ces fichiers. Avant toute application réelle, une sélection approuvée et une autorité de rapprochement actuelles restent nécessaires.
