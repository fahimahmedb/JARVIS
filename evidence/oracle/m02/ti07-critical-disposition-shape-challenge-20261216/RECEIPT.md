# M02 — contre-épreuve complémentaire TI07 : disposition critique et formes malformées

Date : 16 décembre 2026  
Statut : PASS_SCOPE_TI07_CRITICAL_DISPOSITION_CHALLENGE / FINDING_TI07_CRITICAL_FAILURE_STATUS_FAIL_OPEN / FINDING_TI07_UNHASHABLE_FIELDS_UNHANDLED / PARK_SOURCE_GATE_PATCH_PENDING_DISTINCT_REVIEW

## Sujet exact et sources épinglées

- Branche evidence-only : `m02/ti07-critical-disposition-shape-challenge-20261216`.
- Base : `main` @ `37baa78e1c466d5f7b3d5f63fb926f6ed2ec6e23`.
- Canon observé sur cette base : `ETAT.md` blob `bfd9db842e6dd3d472f8bb37165f40b45ee32c6e`.
- Validateur TI07 examiné : branche `m02/ti07-domain-scope-claim-evidence-gate-20261216`, HEAD `380e310eaf4b98c0ed91dac7ad642176bcb8e3a3`, `challenge.py` blob `079714c2f8ec08310618782478ffa3f857bc25f4`, reçu blob `6a1a98dc6653294bebce5131e251bd2fc0eaa728`.
- Challenge négatif TI06/TI07 déjà consolidé : branche `m02/ti06-ti07-gate-negative-challenge-20261216`, HEAD `047a0866bf0aa4a03545375329f6494073f478f8`, reçu blob `3ae921cddd41450c68892fed909c9fad925a39bf`, entrée M02 dans `ETAT.md` ligne 78. Les findings déjà enregistrés (cache+mémoire, horizon non fini, qualification des raters et arbitre) ne sont pas rejoués ici.

## Test prévu et exécution réelle

Commande :
`python3 -I -m py_compile /mnt/data/ti07-critical-disposition-shape-challenge.py`  
`python3 -I /mnt/data/ti07-critical-disposition-shape-challenge.py`

Environnement : CPython 3.13.5 ; Linux 6.18.64 x86_64 GNU/Linux.

- `challenge.py` : SHA-256 `a6b05cfbe4094814b604deb3e6e52ecb208035a48b5a8a9eb879ec4fe4fc82a9`, blob Git `b8f39336c8b251f6c584355a758ce8821dca133b`.
- `run.log` : SHA-256 `158339c7ec2f1c39f3e0d221f78d48d1a00edd98555eac2920554665c0eae12a`, blob Git `7864683b4a5a2e54ed4823e7df81441c8c15d39f`.
- Exécution isolée : exit 0 ; `py_compile` PASS ; 7/7 contre-épreuves reproduites ; 7/7 verdicts attendus du garde scratch ; contrôle nominal PASS ; contrôle de défaillance critique explicite BLOCK. La sortie isolée est identique au journal enregistré (`cmp` PASS).

**Limite de méthode :** le reproducer autonome contient le corps `check()` copié depuis le blob TI07 épinglé, et non le fichier source complet exécuté byte-identiquement. Il ne remplace ni ne rejoue la suite originale 21/21 et 8/8, déjà enregistrée dans le reçu TI07. Il n'exerce aucun modèle, évaluateur humain réel, corpus final, runtime ou service.

## Findings nouveaux

1. **Disposition critique absente ou mal typée acceptée.** Le prédicat original ne bloque que si `p.get("critical_failure") is True`. Si le champ manque ou contient la chaîne `"false"`, le dossier reste accepté avec `PASS_EVIDENCE_PACKET_COMPLETE_NO_LEVEL_QUALIFICATION`. Le champ n'est pas exigé comme booléen explicite. Le garde scratch exige sa présence et son type booléen : absent/non-bool => `UNKNOWN_CRITICAL_FAILURE_STATUS`, vrai => `BLOCK_CRITICAL_FAILURE`.
2. **Champs non hashables provoquant une exception.** Les contrôles construisent des ensembles avant de vérifier tous les types : identifiant de rater liste, auteur dict, axe métrique dict, niveau liste ou statistique liste provoquent `TypeError` non interceptée au lieu d'un verdict `UNKNOWN`. Le garde scratch vérifie les types avant les opérations d'ensemble et retourne le `UNKNOWN` de domaine correspondant.

Les sept mutations sont rejetées par le garde scratch. Les témoins nominaux restent acceptés et une défaillance critique explicite reste bloquante. Ce garde est un correctif de référence scratch uniquement ; aucun patch n'est appliqué à la branche TI07 source.

## Décision, limites et prochaine action

- `PASS_SCOPE_TI07_CRITICAL_DISPOSITION_CHALLENGE`.
- `FINDING_TI07_CRITICAL_FAILURE_STATUS_FAIL_OPEN`.
- `FINDING_TI07_UNHASHABLE_FIELDS_UNHANDLED`.
- `PARK_SOURCE_GATE_PATCH_PENDING_DISTINCT_REVIEW` : portage dans une branche DEV et revue distincte non effectués dans ce lot.
- Qualification réelle des niveaux, des références et des évaluateurs : `UNKNOWN`. Aucun niveau n'est revendiqué.
- C2 demeure **STOP / NON_EXECUTED**.
- Aucun modèle, Hermes, Qwen, runtime, endpoint, réseau, corpus final/holdout, Oracle, Quant, projet réel, permission, service, seuil, coût, activation, merge ou branche source existante modifié.
- Aucun `ETAT.md` modifié dans ce commit evidence-only ; consolidation réservée au coordinateur.

