# M02 — challenge négatif des contrats TI06/TI07

Date : 16 décembre 2026  
Statut : PASS_SCOPE_SOURCE_DERIVED_NEGATIVE_CHALLENGE / FINDING_TI06_SINGLE_MECHANISM_BYPASS / FINDING_TI07_NONFINITE_HORIZON_AND_RATER_QUALIFICATION_BYPASSES / PARK_ADOPTION_PENDING_DISTINCT_REVIEW

## Sujet exact et sources épinglées

- Base de cette branche : `main` @ `488a80de47675f3c0417a439c7649a3936df4e3b` (main observé à la création).
- TI06 : branche `m02/ti06-context-cache-memory-evidence-contract-20261216`, HEAD `8974c53e76245f7ddee287c9dbf49cb68de9e79d`; `challenge.py` blob `d6d6b04428c594b593fa32596186c685f57ad604`; reçu blob `470b67a2dd9d62fcaf6f3e0521dfbbbbced5569f`.
- TI07 : branche `m02/ti07-domain-scope-claim-evidence-gate-20261216`, HEAD `380e310eaf4b98c0ed91dac7ad642176bcb8e3a3`; `challenge.py` blob `079714c2f8ec08310618782478ffa3f857bc25f4`; reçu blob `6a1a98dc6653294bebce5131e251bd2fc0eaa728`.
- Critères : `docs/oracle/m02/02_BESOINS.md` et `docs/oracle/m02/04_STRATEGIE_TESTS.md`, notamment TI06/TI07 et l’exigence d’évaluateurs humains qualifiés, indépendants et aveugles.
- Ce challenge est distinct des branches TI06/TI07 existantes. Aucune de ces branches n’a été modifiée.

## Test prévu et réellement exécuté

Commande : `python3 -I /tmp/m02_ti06_ti07_gate_challenge.py`  
Environnement : CPython 3.13.5, Linux-6.18.64-x86_64-with-glibc2.41.  
Script : `challenge.py`, SHA-256 `4bd42f4a3be1006b4004e74eb33eff2f0b508d257945d81e81ed4380d2868bab`, blob Git `aaeec5ad0caf0dde84d279ffdac0cab81716d835`.  
Journal : `run.log`, SHA-256 `e9845af606fd14fd54c86012008bcba27e9a1b773f27c9f9d54c1c92a63d0425`, blob Git `c0e99c6131e974528861774083243c3f290e2b75`.  
Résultat : exit 0 ; contrôles positifs nominaux PASS ; quatre contre-exemples acceptés par les prédicats actuels reproduits ; les prédicats correctifs proposés rejettent les quatre cas.

**Limite de méthode :** exécution d’un reproducer autonome contenant les prédicats pertinents copiés depuis les blobs source épinglés, et non exécution byte-identique des deux fichiers `challenge.py` d’origine ni de leurs suites complètes. Les findings sont donc des contre-exemples source-derived aux gardes exactes examinées ; aucune qualification de runtime n’en découle.

## Findings

1. **TI06 — ablation non isolée acceptée.** Le garde accepte `mechanism="cache"` avec un bloc `memory` simultanément activé. La paire peut donc varier deux mécanismes tout en étant présentée comme une comparaison cache seule. Correction minimale proposée : refuser `memory` dans le candidat cache et `cache` dans le candidat mémoire ; conserver le contrôle baseline sans l’un ni l’autre.
2. **TI07 — horizon non fini accepté.** Le test exact de type écarte bien les booléens, mais le contrôle `<= 0` accepte `NaN` et `+Infinity`. Correction minimale : exiger une valeur numérique finie et strictement positive.
3. **TI07 — qualité humaine des évaluateurs non contrôlée.** Le prédicat vérifie indépendance/aveugle/identité/ordre, mais ne vérifie ni `human=True`, ni `qualified=True`, ni reçu de qualification. Un dossier de deux évaluateurs explicitement non humains/non qualifiés passe.
4. **TI07 — arbitre tiers insuffisamment aveugle/qualifié.** En cas de désaccord, le prédicat exige `blind=True` et `independent=True`, mais omet l’identité cachée, l’ordre des variantes caché, le caractère humain, la qualification et son reçu. Le contre-exemple tiers non aveugle/non humain passe.

Les contrôles correctifs inclus dans le reproducer préservent les témoins nominaux et rejettent les quatre contre-exemples. Ils ne sont pas un patch appliqué aux branches existantes.

## Décision et limites

- Findings limités aux contrats synthétiques TI06/TI07 ; pas de conclusion sur le backend, la mémoire/cache réels, la qualité d’un modèle ou l’atteinte d’un niveau.
- `UNKNOWN_PERFORMANCE_AND_CONTEXT_ACTUALLY_SERVED` et `UNKNOWN_REAL_REFERENCE_AND_RATER_QUALITY` restent vrais.
- C2 demeure **STOP / NON_EXECUTED**. Aucun corpus final/holdout, lot masqué ou refusé consulté ; aucun modèle, Hermes, Qwen, runtime, endpoint, réseau, Oracle, Quant, service, permission, coût, activation, seuil, code produit, PR, merge ou branche existante modifié.
- Aucun `ETAT.md` modifié dans ce commit evidence-only. Suite logique : correction minimale des deux validateurs dans des branches de travail distinctes, tests de régression ajoutés, puis revue distincte avant adoption. Pas de lancement runtime ni d’accès au final.

