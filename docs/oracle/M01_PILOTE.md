# M01 — Diagnostic mémoire (pilote en lecture seule)

Observations archivées, pas un état temps réel ni une qualification de coexistence.

| Unité | Échantillons | Pic observé (Mio) | Plafond (Mio) | Marge (Mio) | max / oom / oom_kill | Diagnostic |
|---|---:|---:|---:|---:|---|---|
| jarvis-m02-model-0wpekcxf.service | 2 | 4450.77 | 4608.00 | 157.23 | 0 / 0 / 0 | NO_LIMIT_EVENT_OBSERVED |
| jarvis-m02-model-17m9zdns.service | 2 | 4523.42 | 4608.00 | 84.58 | 0 / 0 / 0 | NO_LIMIT_EVENT_OBSERVED |
| jarvis-m02-model-jzqvvu01.service | 10 | 4608.00 | 4608.00 | 0.00 | 373 / 0 / 0 | LIMIT_REACHED_OR_RECLAIM_OBSERVED |
| jarvis-m02-model-cf_awqju.service | 2 | 4608.00 | 4608.00 | 0.00 | 1141 / 0 / 0 | LIMIT_REACHED_OR_RECLAIM_OBSERVED |

Un événement max signale une rencontre du plafond, pas nécessairement un OOM.
Les compteurs ne sont pas additionnés entre échantillons. Aucun résultat agentique déduit.
qualified = false

Source exacte : [16 relevés, 4 invocations](https://github.com/fahimahmedb/JARVIS/blob/cd93c5fe32cb34e8f3f453899bb7490d9ce33cfe/evidence/oracle/M01_LIVE_CGROUP_20261213.jsonl), blob `13b27dd0311b584845dcbdf328805e3e8e690a2a`. Généré par le code `ffa099dc21ea16480f050bead08343d248d0355c` ; essai CLI réel en environnement Mac séparé, sans inférence. Les deux derniers essais ont rencontré le plafond ; aucun OOM observé dans les relevés. Ce diagnostic ne prouve ni disponibilité du modèle ni absence de perturbation Quant.

## Régénérer hors Oracle

Depuis un checkout JARVIS autorisé, sans dépendance autre que Python 3 :

```sh
python3 tools/m01_resource_report.py evidence/oracle/M01_LIVE_CGROUP_20261213.jsonl
```

Ajouter `--json` pour consommer les mêmes résultats dans un autre composant. Aucun accès réseau, lancement de service ou installation. Le code `2` indique une archive invalide/incomplète ; le code `0` indique seulement que le rapport est calculable, jamais une autorisation d'inférence.

## Périmètre pilote

- **Utilisable maintenant** : consultation de cette page depuis GitHub, diagnostic d'archives synthétiques, sonde Oracle en lecture seule sur unité JARVIS exacte déjà active, contrôle de compteurs natifs archivés.
- **Expérimental** : calibration de fixture 64000 tokens via le compteur natif du corps chat ; 15 tests locaux avec compteur substitut, aucun comptage natif long effectué. Variante mémoire à micro-batch réduit, non exécutée.
- **Non disponible** : mission agentique complète qualifiée, contexte utile 64000, preuve de coexistence sous charge utile, exploitation de projets réels et fonctionnement autonome de production. Aucun changement INT01–07.

Cette page est un résultat DEV consultable, pas un nouveau registre d'état. Le canon opérationnel reste [ETAT.md](../../ETAT.md).
