# Rejeu intégral du corpus étendu — 2026-12-14

Scope: archives historiques uniquement, aucune opération hôte, aucun accès Quant, aucune qualification native. Auteur M01.

- Source exacte `tools/m01_resource_report.py`: Git blob `1bb616f6c6a6cd55fd7ea6dad94b5f5a0d3869e2` (15019 octets), vérifiée localement après transport sans perte.
- Corpus intégral reconstruit à partir des 7 sources épinglées dans [RECEIPT.md](RECEIPT.md), tri par monotonic_ns / end_monotonic_ns, lignes originales, LF final: 72352 octets, Git blob `db2ed3c591fee38b6ec5bed1ce2cb0cc2cbde77b`, vérifié localement.
- Python 3.13.5, `python m01_resource_report.py corpus25.jsonl --json`, exécuté, exit 0.
- Sortie primaire [resource-report.json](resource-report.json): 7433 octets, blob `a4afd29f3ce60140d82ab236395055c24ce564e2`, SHA256 `384445702f00e3fcdaa4b36b9cfe7451e8bb5dfed9944c5441efdb6de2e4a05d`.
- Calcul indépendant JavaScript sur les 25 relevés: 150 compteurs bruts io.stat validés, 16 intervalles adjacents, ensemble device 8:0 stable, aucune baisse observée; les 5 fenêtres observées correspondent exactement à la sortie Python (134197248, 142462976, 164098048, 259084288, 2666496 octets dans l'ordre des groupes multi-relevés). 4 fenêtres inconnues (singleton), jamais zéro inventé.
- Deux challenges réellement exécutés sur copies mutées: groupe 1537f3fd1f02499683280f0f9fc14e90, troisième relevé rbytes remplacé par 0 => exit 2, stdout vide; cinquième relevé io.stat supprimé => exit 0, observed_interval.read_bytes null, latest_interval.read_bytes 0. [Journal exact](resource-challenge.log), blob `fa6612c08617ba541261222cde7addded3c0ce17`, SHA256 `6da43ad3a71c8ec918ea8717cb7f631c6a83c0b325b194d7713e8ab08da27d94`.
- 25 relevés, 9 invocations, 4 LIMIT_REACHED_OR_RECLAIM_OBSERVED, 0 OOM observé. `qualified=false`. Aucun changement de code nécessaire.
- Les fenêtres sont partielles; aucune causalité de performance, garantie de coexistence, preuve d'absence de swap entre relevés ou qualification T-CU03. Blocages d'admission inchangés.

Décision: NO_CHANGE_REQUIRED pour l'analyseur; préserver les sorties et soumettre le complément à revue distincte.
