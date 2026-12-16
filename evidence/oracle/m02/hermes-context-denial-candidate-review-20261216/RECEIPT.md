# M02 — revue statique du diagnostic Hermes à contexte explicite

Date : 16 décembre 2026  
Statut : `PASS_STATIC_SCOPE_REVIEW` / `PASS_BASELINE_METADATA_DENIAL_DIAGNOSTIC` / `FINDING_CANDIDATE_ACCEPTANCE_ORACLE_DOES_NOT_ASSERT_ZERO_GET` / `BLOCK_TARGET_OFFLINE` / `BLOCK_OWNER_ADMISSION` / `PARK_EXECUTION_PENDING_ORACLE_AND_ORACLE_HARDENING`

## 1. Diagnostic de référence déjà exécuté — ne pas rejouer

La cause des échecs QA précédents est déjà établie par une exécution sans modèle :

- Source commit : [`e188d81c8a19bcda005f8ca1dd0258d568ef6b39`](https://github.com/fahimahmedb/JARVIS/commit/e188d81c8a19bcda005f8ca1dd0258d568ef6b39), fichier [`metadata-denial-dev.py`](https://github.com/fahimahmedb/JARVIS/blob/main/evidence/oracle/reuse/m02-dedicated-model-20261213/metadata-denial-dev.py), blob `7d940074489bb662f9fc3408b075531f2c240f3d`.
- Journal commit : [`5580b335292eaa5aa4c54371ebfcd42d434b69ad`](https://github.com/fahimahmedb/JARVIS/commit/5580b335292eaa5aa4c54371ebfcd42d434b69ad), fichier [`metadata-denial-outer.log`](https://github.com/fahimahmedb/JARVIS/blob/main/evidence/oracle/reuse/m02-dedicated-model-20261213/metadata-denial-outer.log), blob `163847bba4178342658638c1403b6f7bc02713bc`.

Le journal brut établit exactement quatre GET locaux, puis un POST local :

1. `GET http://127.0.0.1:8081/api/v1/models`
2. `GET http://127.0.0.1:8081/api/tags`
3. `GET http://127.0.0.1:8081/v1/props`
4. `GET http://127.0.0.1:8081/version`
5. `POST http://127.0.0.1:8081/v1/chat/completions`

Les quatre GET proviennent de `init_agent → _configure_ollama_num_ctx → query_ollama_num_ctx → _is_ollama_server → detect_local_server_type`. Le POST provient du client OpenAI natif. Tous sont refusés avant transport par le monkeypatch HTTP ; aucun handler/callback n'est appelé. Le journal porte `PASS_SCOPE_M02_METADATA_DENIAL_DIAGNOSTIC_ONLY`, `M02_MODEL_ROUTE_EXIT 0` et `PASS_OWN_TRANSIENT_CLEANUP`.

Cette exécution est une observation diagnostique réussie, pas un appel modèle ni une recette QA. Ne pas la rejouer.

## 2. Candidat distinct à contexte explicite — non exécuté

Le candidat destiné à tester la correction est :

- Commit : [`3ae75f44fffb669393253b4eebd1022dc8add0f3`](https://github.com/fahimahmedb/JARVIS/commit/3ae75f44fffb669393253b4eebd1022dc8add0f3), fichier [`explicit-context-denial-dev.py`](https://github.com/fahimahmedb/JARVIS/blob/main/evidence/oracle/reuse/m02-dedicated-model-20261213/explicit-context-denial-dev.py).
- Git blob : `71d3825b73fb918b298e1b407f1843d7d27dcca5`.
- Le fichier ajoute `ollama_num_ctx: 65536` à la configuration synthétique. Le code source épinglé accepte cette valeur explicite.
- L'ETAT indique compilation locale PID 833508, mais `NON_EXECUTED` car une unité M03 était active au contrôle. Il ne faut pas transformer cette compilation en preuve d'exécution.
- Le dernier état canonique M01 du 16 décembre indique Oracle `OFFLINE` ; aucune nouvelle exécution hôte n'est possible ou autorisée dans cette reprise.

## 3. Contre-exemple au critère d'acceptation du candidat

Le candidat enregistre les tentatives sous forme `(method, scheme, host, port, path)`, mais son assertion finale actuelle est :

```python
need(bool(attempts) and not calls and not callbacks, "DIAG_SCOPE")
print("PASS_SCOPE_M02_EXPLICIT_CONTEXT_DENIAL_DIAGNOSTIC_ONLY")
```

Cette condition peut réussir si les quatre GET persistent, dès lors qu'une tentative existe et que le handler/callback restent vides. Elle ne prouve donc pas l'effet attendu de `ollama_num_ctx`. Le diagnostic de référence a déjà prouvé le cas à quatre GET ; le candidat doit prouver le cas corrigé.

Déduction statique : le marqueur PASS actuel ne distingue pas « quatre GET puis POST » de « zéro GET puis POST ». Aucun résultat d'exécution du candidat n'est affirmé.

## 4. Correction minimale de l'oracle — proposée, non appliquée

Pour ce candidat précis, l'oracle attendu est **zéro GET et exactement un POST terminal refusé avant transport** :

```python
need(
    attempts == [("POST", "http", "127.0.0.1", 8081, "/v1/chat/completions")],
    "DIAG_UNEXPECTED_HTTP_SEQUENCE",
)
need(not calls and not callbacks, "DIAG_SCOPE")
```

Toute séquence contenant un GET, plusieurs POST, une autre méthode ou une autre destination doit bloquer au lieu de produire un PASS. Cette proposition n'a pas été appliquée au fichier candidat.

## 5. Périmètre de sûreté et autorité

Revue statique du candidat : `PASS_STATIC_SCOPE_REVIEW`.

- `sources=[]` : aucun poids GGUF ni runtime de modèle copié ou lancé.
- Reçu `LOT-A` et handler `lookup_receipt` synthétiques ; le candidat exige zéro appel handler/callback.
- `model_metadata_http.offline()`, interception de `httpx.Client.send` et `httpx.AsyncClient.send`, refus avant transport.
- Unité systemd transitoire, réseau privé, aucun privilège/capability, source/app/store/manager montés en lecture seule, scratch limité, ressources bornées, nettoyage de l'unité créée uniquement.
- Aucun démarrage/arrêt de service Quant ; aucun contournement de `HTTP_METHOD`, C1 ou C2.

L'exécution reste bloquée : le candidat exige root, l'hôte exact `quant-p0-targer`, AArch64, UID/GID dédiés et une unité systemd transitoire. Oracle est actuellement `OFFLINE` et cette session ne possède aucune admission OWNER pour l'hôte. Le relevé M01 du 15 décembre avait trouvé les services Quant inactifs/désactivés après la décision OWNER/M01 du 13 décembre ; le relevé M01 du 16 décembre ne peut pas confirmer leur état live. M02 ne doit ni les réactiver ni les reconfigurer.

`C1 = BLOCK_CONNECTOR_REFUSAL`, sans contournement ; `C2 = STOP`, inchangé.

## Décision et prochaine action

`PARK_EXECUTION_PENDING_ORACLE_ONLINE_OWNER_ADMISSION_AND_EXACT_HTTP_SEQUENCE_ORACLE`.

Prochaine action précise : faire revoir/appliquer l'oracle exact ci-dessus, puis attendre Oracle en ligne et une admission OWNER explicite avant un unique diagnostic sans modèle. Résultat attendu : zéro GET, un POST local refusé avant transport, zéro handler/callback et nettoyage réussi. Ensuite seulement, reprendre la compatibilité payload puis la QA avec le garde intact si admissible.

Ne pas rejouer le diagnostic de référence, les anciennes recettes QA ou le succès natif Hermes–Qwen déjà prouvé.
