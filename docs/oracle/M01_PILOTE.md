# M01 — Diagnostic mémoire (pilote en lecture seule)

Observations archivées, pas un état temps réel ni une qualification de stabilité sous charge complète.

| Unité | Échantillons | Pic observé (Mio) | Plafond (Mio) | Marge (Mio) | max / oom / oom_kill | Diagnostic |
|---|---:|---:|---:|---:|---|---|
| jarvis-m02-model-0wpekcxf.service | 2 | 4450.77 | 4608.00 | 157.23 | 0 / 0 / 0 | NO_LIMIT_EVENT_OBSERVED |
| jarvis-m02-model-17m9zdns.service | 2 | 4523.42 | 4608.00 | 84.58 | 0 / 0 / 0 | NO_LIMIT_EVENT_OBSERVED |
| jarvis-m02-model-jzqvvu01.service | 10 | 4608.00 | 4608.00 | 0.00 | 373 / 0 / 0 | LIMIT_REACHED_OR_RECLAIM_OBSERVED |
| jarvis-m02-model-cf_awqju.service | 2 | 4608.00 | 4608.00 | 0.00 | 1141 / 0 / 0 | LIMIT_REACHED_OR_RECLAIM_OBSERVED |
| jarvis-m02-model-f4fwkch5.service | 3 | 4454.83 | 9216.00 | 4761.17 | 0 / 0 / 0 | NO_LIMIT_EVENT_OBSERVED |

## Activité mesurée entre premier et dernier relevés

| Unité | Fenêtre (s) | CPU-s | Throttling (s agrégées) | Lecture disque (Mio) | Refaults fichier | PSI I/O full (s) |
|---|---:|---:|---:|---:|---:|---:|
| jarvis-m02-model-0wpekcxf.service | 45.033 | 18.959 | 17.630 | 127.980 | 1943 | 8.076 |
| jarvis-m02-model-17m9zdns.service | 79.424 | 11.646 | 10.964 | 135.863 | 0 | 14.119 |
| jarvis-m02-model-jzqvvu01.service | 119.957 | 59.761 | 61.067 | 156.496 | 2194 | 1.812 |
| jarvis-m02-model-cf_awqju.service | 64.558 | 28.089 | 28.592 | 247.082 | 29177 | 8.663 |
| jarvis-m02-model-f4fwkch5.service | 4.068 | 7.700 | 0.000 | 0.156 | 0 | 0.028 |

Fenêtres partielles : le throttling agrégé ne constitue pas un temps mural perdu. Une lecture nulle dans une fenêtre ne prouve pas une absence de contention globale. Les compteurs de tokens natifs et les phases sont nécessaires pour attribuer la latence.
Un événement max signale une rencontre du plafond, pas nécessairement un OOM.
Les compteurs ne sont pas additionnés entre échantillons. Aucun résultat agentique déduit.
qualified = false

Source exacte : [19 relevés, 5 invocations](https://github.com/fahimahmedb/JARVIS/blob/8092b34c36bc6dba00af5a477fbb4ddc69e1c353/evidence/oracle/M01_LIVE_CGROUP_20261213.jsonl), blob `ce22ad50dd12de6dc63dbd58715d82857f94c5cd`. Code `db89537b70db76b17cefd51e99f09a43fb2188b0`. Quatre invocations historiques sous contrainte coexistence, une sur ARM dédié. Les observations sont partielles, pas une comparaison algorithmique contrôlée.

## Bascule OWNER et première boucle native réelle

[Reçu de bascule](https://github.com/fahimahmedb/JARVIS/blob/39f5a60e300f5edf0a9491a1c249b3e5e3e69057/evidence/oracle/M01_OWNER_ARM_CUTOVER_20261213.log) : quant-local-model.service et quant-research-worker-v2.timer arrêtés/désactivés, hashes unit identiques, MemAvailable 8882880→11403976 Kio. [Terminal M02 dédié](https://github.com/fahimahmedb/JARVIS/blob/d00c6e9b414171df5ad04dff1cd30f4418b2e358/evidence/oracle/reuse/m02-dedicated-model-20261213/native-exclusive-arm-cold-outer.log) blob `876704a4fc8f733312dc3bd224f52d2f6146b3d4` : 2 threads, Q8/slot65536, 9 Gio, quota CPU retiré, swap0, garde OS2 Gio ; boucle outil synthétique native PASS, HTTP200×2, 67.036+17.948=84.984s d'appels, préfill13.6536 t/s, decode5.1786 t/s au premier tour, deuxième 954 tokens dont871 cache/83 frais, sortie exacte. Pas de preuve contexte >=64000 ni qualification INT. Pic M01 observé 4454.83 Mio, marge4761.17 Mio ; fenêtre4.068s/7.700 CPU-s, throttling0, max/oom0 ; min hôte sur run 6626140 Kio selon journal M02, nettoyage PASS. Rapport et compteurs calculés sur Mac facultatif PID25884, 0.057916s mesurées Python, maxrss16912384 octets, [preuve](https://github.com/fahimahmedb/JARVIS/blob/5638b633bc04a67bc16da6c3ab6b3816b7dfb688/evidence/oracle/M01_MAC_OFFLOAD_DEDICATED_20261213.log) blob e9e42ee0bf6e662756f1d08138d57c67ac4e4762. Les deux réponses sont INSUFFICIENT_CONTEXT (844 et954 tokens), aucun faux PASS 64K. Aucun nouveau modèle ni service sur Mac. AMD : accès SSH non démontré, aliases non résolus ; pas de VM recréée.

## Régénérer hors Oracle

Depuis un checkout JARVIS autorisé, sans dépendance autre que Python 3 :

```sh
python3 tools/m01_resource_report.py evidence/oracle/M01_LIVE_CGROUP_20261213.jsonl
```

Ajouter `--json` pour consommer les mêmes résultats dans un autre composant. Aucun accès réseau, lancement de service ou installation. Le code `2` indique une archive invalide/incomplète ; le code `0` indique seulement que le rapport est calculable, jamais une autorisation d'inférence.

## Périmètre pilote

- **Utilisable maintenant** : consultation de cette page depuis GitHub, diagnostic d'archives synthétiques, sonde Oracle en lecture seule sur unité JARVIS exacte déjà active, contrôle de compteurs natifs archivés.
- **Expérimental** : calibration de fixture 64000 tokens via le compteur natif du corps chat ; 18 tests locaux avec compteur substitut, dont comparaison contrôlée du préambule, aucun comptage natif long effectué. Variante mémoire à micro-batch réduit, non exécutée. Tokenizer natif vocab-only présent dans l'archive : deux tentatives arrêtées par garde de concurrence, puis unité transitoire créée mais refus systemd avant exécution (`218/CAPABILITIES`, namespace réseau non disponible pour le gestionnaire utilisateur). Aucun comptage natif nouveau, aucune protection réduite. [Candidat expérimental](https://github.com/fahimahmedb/JARVIS/blob/3844607163d5b3c6b51e42348283bde2f711afc2/tools/m01_vocab_probe.py) compilé, non exécuté dans son enveloppe. Utiliser le compteur natif sur le transport M02 déjà admis ; ne pas relancer ce chemin user-systemd sans changement effectif de capacité.
- **Non disponible** : qualification finale agentique/INT, contexte utile 64000, stabilité sous charge longue et autonomie permanente, exploitation de projets réels et fonctionnement autonome de production. Aucun changement INT01–07.

Cette page est un résultat DEV consultable, pas un nouveau registre d'état. Le canon opérationnel reste [ETAT.md](../../ETAT.md).
