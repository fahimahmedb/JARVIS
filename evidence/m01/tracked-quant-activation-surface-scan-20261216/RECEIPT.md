# M01 — inventaire statique des surfaces d’activation/restauration Quant suivies

Date : 2026-12-16

**Statut :** `PASS_SCOPE_TRACKED_SOURCE_INVENTORY` / `FINDING_CONDITIONAL_RESTORE_CALLS` / `UNKNOWN_HOST_AND_EXTERNAL_PATHS` / `PARK_NO_EXECUTION`

## Identité de la source et méthode

- Dépôt : `fahimahmedb/JARVIS`
- `main` observé : `fc4ca7b3fb365b98d95381884d4e81cf87bbe258`
- Arbre Git : `8cfe03da294b62406e5c8e269dcfdc4fa2aaf6fe` ; 843 blobs, réponse non tronquée.
- Inspection statique en lecture seule des 10 scripts shell suivis, des 17 modules `jarvis/*.py`, de 12 outils M01/Oracle ciblés et des deux unités sous `deploy/systemd/`.
- Motifs recherchés : `systemctl`, `systemd-run`, `quant-local-model`, `quant-research-worker`, `subprocess.Popen/run`, `os.system`, `sudo`.
- Aucun shell, script, service, processus ou test runtime n’a été exécuté. Ce lot est un inventaire de sources suivies, pas une inspection exhaustive des 843 fichiers ni de l’hôte.

## Résultats

### Unités systemd

- `deploy/systemd/jarvis-oracle.service`, blob `e51f3c0b0c79c14136cf5a3c15171c80fdeea22b`, contient sur `main` `Requires=quant-local-model.service` avec `After=`.
- `deploy/systemd/jarvis-oracle.timer`, blob `0e25a087894f8f706ddac059f0e830633ba0b5ed`.
- Le candidat PR #101 remplace `Requires=` par `Requisite=`, mais son finding séparé de test multi-valeurs demeure : ce reçu ne requalifie ni ne corrige PR #101.

### Scripts de déploiement

| Fichier et blob | Occurrences et garde observées |
|---|---|
| `deploy/hermes/oracle_acquire.sh` — `3b0f9537678c5a90bc8adf933841c01e9dedd61c` | Ligne 22 : `systemctl show` uniquement ; aucun démarrage/arrêt. |
| `deploy/hermes/oracle_qwen_gate.sh` — `1b87f66904d81b4703e1e736e5bc94b92cba995d` | `systemctl start` du modèle/timer aux lignes 40/45 dans le nettoyage. Les flags `MODEL_TOUCHED`/`TIMER_TOUCHED` sont armés après les préconditions actives des lignes 118–130 et avant leur arrêt : restauration d’un état préalablement actif. |
| `deploy/hermes/oracle_qwen_repair.sh` — `89c883e4f24b48393aaa50b48f14a48b9de6b102` | `systemctl start` du modèle/timer aux lignes 58/62 dans le nettoyage. Les vérifications d’activité précèdent les flags et arrêts aux lignes 72–85 : restauration d’un état préalablement actif. |
| `deploy/oracle_m01_repair.sh` — `9606b416a15d033617bc7bb57057ebd3dd657677` | Restauration du timer à la ligne 78 seulement après constat actif et arrêt aux lignes 91–98 ; aucun démarrage du modèle. |
| `deploy/oracle_m02_stage.sh` — `1e6ef9f5840c3cab99e1bdad8ec8221823dfec0f` | Restauration du timer à la ligne 29 uniquement si `WAS_ACTIVE=1`, flag posé après constat actif et arrêt aux lignes 42–44. Timer initialement inactif : pas de démarrage par ce chemin. |
| `deploy/oracle_stage.sh` — `35697c2cf5fc9790af9027d8b5b4eba3f239aa81` | Même schéma : restauration du timer à la ligne 60 uniquement si actif avant l’arrêt aux lignes 73–77. |

Les quatre scripts shell d’évidence M03 suivis sous `evidence/oracle/reuse/m03-native-restore-20261213/` emploient des unités temporaires de fixture ; le scan n’y a trouvé aucune référence aux unités Quant.

### Code applicatif et outils

- Dans les 17 modules `jarvis/*.py`, aucun appel `systemctl`/`systemd-run` ni référence aux unités Quant n’a été trouvé. Les occurrences de sous-processus observées concernent le transport modèle, Git et le lecteur documentaire.
- Dans les 12 outils M01/Oracle ciblés, le seul appel `systemctl` est `tools/m01_cgroup_probe.py:117` (`systemctl show`, lecture d’état). Les autres occurrences de sous-processus observées concernent notamment `llama-tokenize` et `sandbox-exec`, pas une activation Quant.

## Déduction bornée

Dans les sources suivies et ciblées ci-dessus, aucun chemin `systemctl start` permettant de faire passer une unité Quant initialement inactive à active n’a été trouvé. Les appels `start` observés sont des restaurations conditionnelles après constat préalable d’un état actif.

Cela ne prouve pas l’absence de chemins hors dépôt, de drop-ins locaux, d’unités ajoutées sur Oracle, d’un appelant externe, ni l’état actuel de l’hôte. Le mode Git des scripts est `100644` ; cela ne prouve ni leur invocabilité ni leur impossibilité d’invocation via un interpréteur.

## Autorité, décision et limites

- `MANDAT.md` blob `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`, ligne 32 : ne pas rejouer ni réactiver Quant sans nouvelle décision OWNER.
- Le dernier relevé hôte consigné dans ETAT date du 15 décembre 2026 ; il n’est pas une observation live au 16 décembre. État actuel des unités : `UNKNOWN`.
- Décision : `PARK_NO_EXECUTION`. Ne lancer aucun des scripts ci-dessus et ne pas tester une restauration sur Oracle sans nouvelle décision OWNER et admission applicable.
- Aucun `systemctl`, `systemd-run`, sudo, accès Oracle, appel réseau, modification de droit/token, service, processus, ressource, donnée, configuration, STOP ou activation n’a été effectué ou modifié.
- Le finding PR #101 `SYSTEMD_POLICY_LIST_VALUE_BYPASS` reste distinct et ouvert ; aucune modification de sa branche ni de ses fichiers n’a été faite.

**Prochaine action admissible :** aucune action runtime tant qu’une nouvelle décision OWNER ne l’autorise pas. Si elle intervient, réconcilier d’abord l’état live exact, les drop-ins et l’appelant autorisé ; ne pas rejouer les scripts historiques par défaut.
