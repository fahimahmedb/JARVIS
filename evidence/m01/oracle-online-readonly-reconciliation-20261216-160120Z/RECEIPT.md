# M01 — retour Oracle : réconciliation read-only
Date appareil UTC : 2026-12-16 16:01:20–16:01:37 (17:01 CET).
Base canonique observée : main ac0f098d81e931ec647296857dd318aac7a87965 ; ETAT blob b90ba54543e43a473ffb9950f8fc3514ed8bbd03.
Référence historique relue : evidence/m01/quant-readonly-recheck-20261215/RECEIPT.md, commit 563b00410f84f215b04a13332a519ed19f8a836b, blob 4143d52bcd49a2c62197704640e4977b8687af23.
## Exécution constatée
Desktop Commander list_devices : quant-p0-targer Online (last seen 5m ago), MacBook-Air.lan Online. list_remote_tool_calls : aucun appel conservé. Deux commandes de lecture seule terminées sur quant-p0-targer, PID 878399 puis 878412 ; aucun sudo, aucun démarrage/arrêt, aucune écriture hôte.
PID 878399 : date UTC, hostname, systemctl show --no-pager -p Id -p LoadState -p ActiveState -p SubState -p UnitFileState -p MainPID sur les quatre premières unités ci-dessous, lecture des quatre lignes mémoire de /proc/meminfo, df -B1 --output=avail / /var/tmp, systemctl list-units --no-pager --no-legend --state=active,activating,deactivating 'jarvis-*.service' 'jarvis-*.timer', date UTC. Horloge début/fin 16:01:20Z, hostname exact quant-p0-targer. PID 878412 : mêmes propriétés systemctl pour les deux dernières unités, ps -u 994 -o pid=,comm= (sortie vide, PS_EXIT=1), horloge début/fin 16:01:37Z. Le connecteur indique les deux processus terminés ; code de sortie global non affiché.
| Unité | LoadState | ActiveState | SubState | UnitFileState | MainPID |
|---|---|---|---|---|---|
| quant-local-model.service | loaded | inactive | dead | disabled | 0 |
| quant-research-worker-v2.timer | loaded | inactive | dead | disabled | — |
| quant-research-worker-v2.service | loaded | failed | failed | static | 0 |
| quant-research-worker.timer | loaded | inactive | dead | disabled | — |
| quant-research-worker.service | loaded | inactive | dead | static | 0 |
| quant-sec-capture.service | loaded | inactive | dead | disabled | 0 |
Mémoire observée (kB / KiB au sens proc Linux) : MemTotal 12211460, MemAvailable 11223048, SwapTotal 0, SwapFree 0. df : / et /var/tmp chacun 40609112064 octets disponibles. Aucun résultat list-units JARVIS dans les états filtrés ; aucun PID UID994 dans la seconde observation. Aucun inventaire des autres processus ou des fichiers unitaires, drop-ins, chemins protégés, réseaux, permissions ou facturation.
## Conclusion bornée
- PASS_SCOPE_ORACLE_REACHABLE_READ_ONLY : connexion effectivement répondante, deux lectures terminées.
- PASS_SCOPE_QUANT_SIX_NAMED_UNIT_STATES_MATCH_PRIOR_SNAPSHOT : les quatre propriétés comparables correspondent au reçu du 15/12 pour 6/6 unités. NO_CHANGE_REQUIRED_QUANT : ne pas réparer le service failed, ne pas réactiver Quant. Deux instantanés ne prouvent pas l'absence de transition entre eux.
- UNKNOWN_GLOBAL_QUIESCENCE : les listes vides ne sont pas un verrou, n'excluent pas tous les processus, et ne prouvent pas l'arrêt d'un ancien chat. Pas de réservation.
- Ressources à titre indicatif uniquement : pas de statvfs du répertoire dédié, pas de st_dev ni de préflight d'admission du lot ; revalider si/uniquement si une opération future est effectivement autorisée.
- Hermes : préparation historique acquise dans son scope ; reçu terminal complet PASS_HERMES_ISOLATED_SOURCE_BOOTSTRAP toujours non démontré par cette lecture. Aucun accès au chemin précédemment refusé, aucun rejeu, aucun C2. STOP et admissions existantes inchangés.
- Aucun test de logiciel, installation, service, modèle, token, droit, permission, projet réel ou coût additionnel engagé. Pas de prétention de disponibilité permanente.
Prochain geste : transmettre le retour Oracle aux titulaires via #21 ; retrouver le témoin terminal Hermes par la seule voie déjà autorisée, sans rejouer ni contourner. Toute opération partagée demeure soumise à ses propres conditions, STOP et permissions.