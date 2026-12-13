# M01 — Diagnostic mémoire (pilote en lecture seule)

Observations archivées, pas un état temps réel ni une qualification de coexistence.

| Unité | Échantillons | Pic observé (Mio) | Plafond (Mio) | Marge (Mio) | max / oom / oom_kill | Diagnostic |
|---|---:|---:|---:|---:|---|---|
| jarvis-m02-model-0wpekcxf.service | 2 | 4450.77 | 4608.00 | 157.23 | 0 / 0 / 0 | NO_LIMIT_EVENT_OBSERVED |
| jarvis-m02-model-17m9zdns.service | 2 | 4523.42 | 4608.00 | 84.58 | 0 / 0 / 0 | NO_LIMIT_EVENT_OBSERVED |
| jarvis-m02-model-jzqvvu01.service | 10 | 4608.00 | 4608.00 | 0.00 | 373 / 0 / 0 | LIMIT_REACHED_OR_RECLAIM_OBSERVED |
| jarvis-m02-model-cf_awqju.service | 2 | 4608.00 | 4608.00 | 0.00 | 1141 / 0 / 0 | LIMIT_REACHED_OR_RECLAIM_OBSERVED |

## Activité mesurée entre premier et dernier relevés

| Unité | Fenêtre (s) | CPU-s | Throttling (s agrégées) | Lecture disque (Mio) | Refaults fichier | PSI I/O full (s) |
|---|---:|---:|---:|---:|---:|---:|
| jarvis-m02-model-0wpekcxf.service | 45.033 | 18.959 | 17.630 | 127.980 | 1943 | 8.076 |
| jarvis-m02-model-17m9zdns.service | 79.424 | 11.646 | 10.964 | 135.863 | 0 | 14.119 |
| jarvis-m02-model-jzqvvu01.service | 119.957 | 59.761 | 61.067 | 156.496 | 2194 | 1.812 |
| jarvis-m02-model-cf_awqju.service | 64.558 | 28.089 | 28.592 | 247.082 | 29177 | 8.663 |

Fenêtres partielles : le throttling agrégé ne constitue pas un temps mural perdu. Une lecture nulle dans une fenêtre ne prouve pas une absence de contention globale. Les compteurs de tokens natifs et les phases sont nécessaires pour attribuer la latence.
Un événement max signale une rencontre du plafond, pas nécessairement un OOM.
Les compteurs ne sont pas additionnés entre échantillons. Aucun résultat agentique déduit.
qualified = false

Source exacte : [16 relevés, 4 invocations](https://github.com/fahimahmedb/JARVIS/blob/cd93c5fe32cb34e8f3f453899bb7490d9ce33cfe/evidence/oracle/M01_LIVE_CGROUP_20261213.jsonl), blob `13b27dd0311b584845dcbdf328805e3e8e690a2a`. Code `db89537b70db76b17cefd51e99f09a43fb2188b0`, CLI réelle testée hors Oracle, sans inférence. Diagnostic partiel : sur la dernière fenêtre nonstream de 2,015 s, CPU 1,014 s, throttling 1,037 s agrégées, 0 octet lu et aucun refault ajouté. Sur la fenêtre compacte de 64,558 s, CPU 28,089 s, 247,082 Mio lus et 29 177 refaults. Ni causalité unique ni comparaison contrôlée des profils.

## Résultat terminal compact

[Trace native PID825678](https://github.com/fahimahmedb/JARVIS/blob/2133d8272f855be71c393556cec35220abe1aeed/evidence/oracle/M01_COMPACT_TERMINAL_20261213.log) : requête native 4 467 octets contre 9 456 précédemment (−52,76 % d'octets, pas de tokens) ; préfill partiel 688 tokens, 57 %, 199,95 s, 3,44 t/s ; timeout DEV 370 s, exit transitoire41, nettoyage PASS. Aucune réponse complète ni dispatch. Le contexte long et l'autonomie ne sont pas démontrés.

## Régénérer hors Oracle

Depuis un checkout JARVIS autorisé, sans dépendance autre que Python 3 :

```sh
python3 tools/m01_resource_report.py evidence/oracle/M01_LIVE_CGROUP_20261213.jsonl
```

Ajouter `--json` pour consommer les mêmes résultats dans un autre composant. Aucun accès réseau, lancement de service ou installation. Le code `2` indique une archive invalide/incomplète ; le code `0` indique seulement que le rapport est calculable, jamais une autorisation d'inférence.

## Périmètre pilote

- **Utilisable maintenant** : consultation de cette page depuis GitHub, diagnostic d'archives synthétiques, sonde Oracle en lecture seule sur unité JARVIS exacte déjà active, contrôle de compteurs natifs archivés.
- **Expérimental** : calibration de fixture 64000 tokens via le compteur natif du corps chat ; 18 tests locaux avec compteur substitut, dont comparaison contrôlée du préambule, aucun comptage natif long effectué. Variante mémoire à micro-batch réduit, non exécutée. Tokenizer natif vocab-only présent dans l'archive : deux tentatives arrêtées par garde de concurrence, puis unité transitoire créée mais refus systemd avant exécution (`218/CAPABILITIES`, namespace réseau non disponible pour le gestionnaire utilisateur). Aucun comptage natif nouveau, aucune protection réduite. [Candidat expérimental](https://github.com/fahimahmedb/JARVIS/blob/3844607163d5b3c6b51e42348283bde2f711afc2/tools/m01_vocab_probe.py) compilé, non exécuté dans son enveloppe. Utiliser le compteur natif sur le transport M02 déjà admis ; ne pas relancer ce chemin user-systemd sans changement effectif de capacité.
- **Non disponible** : mission agentique complète qualifiée, contexte utile 64000, preuve de coexistence sous charge utile, exploitation de projets réels et fonctionnement autonome de production. Aucun changement INT01–07.

Cette page est un résultat DEV consultable, pas un nouveau registre d'état. Le canon opérationnel reste [ETAT.md](../../ETAT.md).
