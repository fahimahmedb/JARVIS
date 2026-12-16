# M02 — revue statique du diagnostic Hermes sans modèle

Date : 16 décembre 2026  
Statut : `PASS_STATIC_SCOPE_REVIEW` / `FINDING_DIAGNOSTIC_ACCEPTANCE_ORACLE_WEAK` / `BLOCK_TARGET_OFFLINE` / `BLOCK_OWNER_ADMISSION` / `PARK_EXECUTION_PENDING_ORACLE_HARDENING`

## Sujet exact

Candidat déjà présent dans JARVIS :

- Commit : [`3ae75f44fffb669393253b4eebd1022dc8add0f3`](https://github.com/fahimahmedb/JARVIS/commit/3ae75f44fffb669393253b4eebd1022dc8add0f3), ancêtre de `main` au contrôle.
- Fichier : [`explicit-context-denial-dev.py`](https://github.com/fahimahmedb/JARVIS/blob/main/evidence/oracle/reuse/m02-dedicated-model-20261213/explicit-context-denial-dev.py)
- Git blob : `71d3825e4d760cf435d2e7b5ec83e8cc5a8b04a7`.
- État canonique avant cette revue : candidat `NON_EXECUTED`; deux recettes QA précédentes arrêtées avant inférence/handler par le garde `HTTP_METHOD`; quatre GET de détection locale signalés. Aucun rejeu des PID ou recettes antérieurs.

## Périmètre statique observé

Le candidat est un diagnostic sans modèle, distinct du précédent `PASS_DEV_HERMES_QWEN_NATIVE_TOOL_LOOP_ONLY` :

- `sources=[]` : aucun poids GGUF ni runtime de modèle copié ou lancé.
- Source Hermes et pins SHA vérifiés par le script ; app, store et manager montés en lecture seule ; écriture limitée au scratch.
- Handler `lookup_receipt` et reçu `LOT-A` synthétiques. Le résultat attendu est zéro appel du handler et zéro callback.
- `model_metadata_http.offline()` est activé ; `httpx.Client.send` et `httpx.AsyncClient.send` sont remplacés par des fonctions qui journalisent méthode/URL/stack puis refusent avant transport. POST déclenche `DiagnosticEnd`; les autres méthodes déclenchent `RuntimeError`.
- Unité systemd transitoire, réseau privé, aucun privilège/capability, mounts source/app/store/manager en lecture seule, limites CPU/mémoire/tâches, et nettoyage visant uniquement l'unité créée par le candidat.
- Aucun `systemctl start/stop` d'un service Quant ; aucun contournement du garde `HTTP_METHOD`, de C1 ou de C2.

Conclusion de périmètre : `PASS_STATIC_SCOPE_REVIEW`. Le code est conçu pour observer et refuser les requêtes avant transport, sans modèle ni handler réel. Cela ne constitue pas une preuve d'exécution ou de runtime.

## Contre-exemple au critère d'acceptation

Le candidat enregistre chaque tentative sous la forme :

`(method, scheme, host, port, path)`.

Mais son assertion finale est seulement :

```python
need(bool(attempts) and not calls and not callbacks, "DIAG_SCOPE")
print("PASS_SCOPE_M02_EXPLICIT_CONTEXT_DENIAL_DIAGNOSTIC_ONLY")
```

Cette condition exige une tentative quelconque et zéro handler/callback ; elle n'exige **pas** qu'un POST ait été atteint. Le marqueur `DIAG_FIRST_POST_DENIED_NO_TRANSPORT` n'est émis que si un POST est effectivement intercepté, mais le marqueur PASS final ne l'exige pas. Le script ne vérifie pas non plus que toutes les requêtes observées sont locales ni que le nombre de GET est rapproché des quatre GET antérieurement observés.

Déduction statique : si l'agent absorbe une erreur GET et retourne sans atteindre POST, une trace non vide pourrait satisfaire le critère actuel. Ce cas n'a pas été exécuté ; c'est une faiblesse de l'oracle, pas un résultat observé.

## Correction minimale proposée — non appliquée

Avant toute exécution OWNER-admise, renforcer le critère après `run_conversation` :

```python
methods = [row[0] for row in attempts]
gets = [row for row in attempts if row[0] == "GET"]
posts = [row for row in attempts if row[0] == "POST"]
need(len(gets) >= 1, "DIAG_GET_NOT_OBSERVED")
need(len(posts) == 1 and methods[-1] == "POST",
     "BLOCK_DIAG_POST_NOT_REACHED_OR_MULTIPLE")
need(all(row[0] in ("GET", "POST") and row[1] == "http"
         and row[2] == "127.0.0.1" and row[3] == 8081
         for row in attempts), "DIAG_NONLOCAL_TARGET")
need(not calls and not callbacks, "DIAG_SCOPE")
```

Conserver le nombre exact de GET observé dans le journal et le comparer aux quatre appels antérieurs ; ne pas coder `PASS` si POST n'a pas été atteint. Ce correctif n'est qu'une proposition de revue : aucun fichier candidat n'a été modifié.

## Autorité, disponibilité et décision

- Le candidat exige root, l'hôte exact `quant-p0-targer`, l'architecture AArch64, UID/GID dédiés, l'absence de processus UID 994 et l'absence d'autre unité JARVIS active ; il crée une unité systemd transitoire et lit le store/manager/app dédiés en lecture seule.
- Le dernier état canonique M01 du 16 décembre indique Oracle `OFFLINE`; aucun état live des unités Quant n'est disponible. Le relevé du 15 décembre les avait trouvées inactives/désactivées, après la décision OWNER/M01 du 13 décembre de mettre fin à la coexistence Quant. Ne pas réactiver ni reconfigurer ces services.
- L'exécution sur l'hôte nécessite disponibilité et admission OWNER distincte. Cette session ne possède pas cette admission et n'a pas accès à l'hôte.
- `C1 = BLOCK_CONNECTOR_REFUSAL`, sans contournement ; `C2 = STOP`, inchangé.
- Aucun modèle, réseau externe, handler réel, projet utilisateur, installation, dépense, service persistant ou effet partagé n'a été utilisé.

Décision : `PARK_EXECUTION_PENDING_ORACLE_ONLINE_OWNER_ADMISSION_AND_ACCEPTANCE_ORACLE_HARDENING`. Prochaine action précise : faire corriger/revoir l'oracle du candidat, puis attendre la disponibilité Oracle et une admission OWNER explicite avant un unique diagnostic sans modèle. Ne pas rejouer les anciennes recettes QA ni le succès natif déjà prouvé.
