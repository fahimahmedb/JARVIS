# M01 — Recontrôle read-only des unités Quant

Date : 15 décembre 2026  
Appareil : `quant-p0-targer`  
Horloge de l'appareil lue après le relevé : `2026-12-15T14:46:38Z` (non réconciliée avec l'horloge de conversation).  
Périmètre : état des unités systemd et processus visibles, lecture seule. Aucun effet partagé recherché.

## Identité et commandes réellement exécutées

Identité de la commande : UID/GID `1001(ubuntu)`, groupes `1001,4,24,30`.

Commande de statut, sans sudo :
```sh
systemctl show "$unit" --property=ActiveState --property=SubState --property=UnitFileState --property=MainPID --no-pager
```
Exécutée pour les six unités listées ci-dessous. Un relevé `ps -eo uid,pid,comm,args` a également filtré UID 994 et les processus dont la ligne contenait `jarvis|hermes|llama|quant`.

## Résultats observés

| Unité | ActiveState | SubState | UnitFileState | MainPID |
|---|---|---|---|---:|
| `quant-local-model.service` | inactive | dead | disabled | 0 |
| `quant-research-worker-v2.timer` | inactive | dead | disabled | — |
| `quant-research-worker-v2.service` | failed | failed | static | 0 |
| `quant-research-worker.timer` | inactive | dead | disabled | — |
| `quant-research-worker.service` | inactive | dead | static | 0 |
| `quant-sec-capture.service` | inactive | dead | disabled | 0 |

Aucun processus UID 994 n'est apparu dans le relevé filtré. Aucun processus distinct de modèle/worker JARVIS ou Quant n'a été affiché ; la sortie montrait le shell de vérification et le processus `awk` associés à cette commande.

Un processus SSH `jarvis-owner@pts/2` était visible. Son activité et son lien éventuel avec un ancien chat ne sont pas attribuables. `list_sessions` n'a retourné aucune session Desktop Commander active et `list_remote_tool_calls` aucun appel distant conservé en arrière-plan.

## Comparaison, limites et décision

Les états systemd observés correspondent aux états du précédent relevé M01 #7737952603 (14:14:07Z). Les fichiers unitaires n'ont pas été re-hachés dans ce lot ; aucune affirmation nouvelle sur leur intégrité n'est faite.

- `PASS_SCOPE_QUANT_READ_ONLY_RECHECK` : les six états systemd ont été relus sans privilège.
- `NO_CHANGE_REQUIRED_QUANT` : aucune différence d'état par rapport au relevé M01 précédent.
- `PARK_ORACLE_SHARED_SESSION_ACTIVITY_UNKNOWN` : le shell SSH présent empêche de conclure à une quiescence globale ; aucun nouveau travail partagé sur l'hôte n'est lancé.
- Aucune conclusion sur l'arrêt de l'ancien chat M01 ; son activité reste UNKNOWN.

Tests logiciels : NON_APPLICABLE (relevé d'état, aucun code modifié).  
Effets : aucun `sudo`, aucune écriture, aucun changement de compte, permission, service, unité, donnée, quota, coût ou configuration. Aucun modèle lancé.

## Hermes — frontière inchangée

La recherche GitHub du marqueur exact `PASS_HERMES_ISOLATED_SOURCE_BOOTSTRAP` sur la branche par défaut n'a retourné aucun résultat. Les reçus M01/M02 disponibles continuent de documenter la création du compte et le déplacement de la source, mais pas la vérification intérieure sous UID 994. Le résultat final reste UNKNOWN / `BLOCK_TECHNICAL_CONFIRMATION_BOOTSTRAP_VERIFY`.

Ne pas rejouer le bootstrap, ne pas tenter de lire le chemin protégé depuis UID 1001, ne pas demander de mot de passe et ne pas contourner EACCES.

## Prochaine action

Retrouver uniquement le reçu terminal déjà produit par la voie OWNER autorisée, ou l'étape exacte déjà exécutée sous l'identité dédiée. Aucun rejeu de préparation ni changement de service n'est autorisé par ce reçu.
