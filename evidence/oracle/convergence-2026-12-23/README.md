# Convergence technique P0 ↔ Oracle ARM (`dev/p1-oracle-p0-convergence-20261223`)

> **Mise à jour candidat post-#153 :** les instructions de bascule dans la note ci-dessous sont historiques et ne s’appliquent pas au candidat. Une suite unitaire verte ne vaut pas qualification ARM ni autorisation de bascule. [Remise et procédure privée actuelles](../../../docs/oracle/QUALIFICATION_CONVERSATION_PRIVEE.md).


## Périmètre et niveaux de maturité réels

| Capacité | Niveau démontré | Preuve / limite |
|---|---|---|
| Réconciliation Git (`dev/p0-unified-core-20261222` @ `f5905203` + `feature/continuous-learning-probe` @ `7f8706f5`) | INTÉGRÉ (branche dédiée) | Merge sans conflit ; `jarvis/core.py` et `deploy/conversation/p0_core.py` strictement identiques octet-pour-octet |
| Garde gouvernance étendue à `deploy/conversation/` (`p0_core.py`, AST `gpt-oss`, directives `quant-` dans `install`) | TESTÉ | `tools/check_governance.py` et `tests/test_p04_governance.py` + `tests/test_p1_oracle_convergence.py` |
| Baux `p0_core.Store`, mémoire Git lecture seule à SHA exact, boucle agentique bornée et vérificateur indépendant (`/mission`) | CONSTRUIT → TESTÉ (local avec vrai Hermes épinglé, sans Qwen ARM) | `deploy/conversation/p0_missions.py`, `deploy/conversation/test_p0_missions.py` (E2E 2 appareils, redémarrage, idempotence, CP1–CP6) |
| Service Oracle ARM (`qwen.sock` `Qwen3.5-4B-Q4_K_M`, Safari iPhone physique) | DÉPLOYÉ/UTILISÉ pour `7f8706f5` ; **NON ENCORE DÉPLOYÉ** pour cette branche | Accès SSH Oracle absent de cet environnement ; bascule et qualification live à exécuter sur Oracle ARM |

Les protections historiques restent intactes : budget additionnel **0 EUR**, non-réactivation Quant-Trade, `OUTCOME_UNKNOWN_NO_RESUBMIT` sur J1 (`JARVIS-recette` jobs `157208670063` / `157224220916`), auteurs uniques par branche (`main` et branches M01–M06/#148–#152 non modifiés).

## Qualification live sur Oracle ARM (en une commande, profil jetable)

Depuis la racine installée sur Oracle ARM (contenant `hermes/`, `deps/`, `qwen.sock`, et `app/` mis à jour sur cette branche), sans toucher la base `conversation/` en production :

```bash
PYTHONPATH="$PWD/app:$PWD/hermes:$PWD/deps" \
  /usr/bin/python3 -BS app/qualify_oracle_agentic.py \
  --live-qwen --repo /chemin/vers/clone/JARVIS \
  --out /tmp/qualify-p1-oracle.json
```

Le script :
1. Exécute toute la suite `app/test_*.py` dans des profils temporaires jetables.
2. Si `qwen.sock` est disponible, soumet 3 vraies missions `/mission jarvis@<HEAD>` contre `Qwen3.5-4B-Q4_K_M` avec vérification `observe_peer` (`local_peer_and_mapped_file`).
3. Écrit un reçu JSON synthétique vérifiable sans modifier l'instance active.

Une fois ce reçu vert, basculer le service avec `app/install`, requalifier l'Atelier V1 sur la nouvelle `release_id()` (`skills_runtime.VERSIONED` inchangé), puis vérifier le parcours physique `/mission jarvis` + STOP/reprise depuis Safari iPhone.

## Vérification de la règle Atelier historique

`evidence/oracle/conversation-2026-12-23/ops/verify_workshop.py` conserve l'intégralité des 10 fichiers dans `skills_runtime.VERSIONED`. Comme cette branche modifie `chat.py`, `app.js`, `index.html` et `style.css`, la nouvelle `release_id()` diffère de celle du reçu historique `code-pilot.json` : le vérificateur contrôle désormais cryptographiquement `code-pilot.json` contre les blobs exacts du commit `0c57b2e90722a6a3683d6b596cb720ffe166e2c5` et rappelle explicitement que l'Atelier devra être requalifié lors de la bascule sur Oracle ARM.
