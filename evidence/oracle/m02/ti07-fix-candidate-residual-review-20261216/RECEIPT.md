# M02 — revue résiduelle du candidat de correction TI07

Date : 16 décembre 2026  
Statut : PASS_SCOPE_TI07_FIX_CANDIDATE_RESIDUAL_REVIEW / FINDING_TI07_FIX_RATER_GUARD_UNHASHABLE_TYPEERROR / FINDING_TI07_CRITICAL_DISPOSITION_NOT_COVERED / PARK_FIX_CANDIDATE_REVISION_PENDING

## Sujet et sources épinglées

- Branche evidence-only : `m02/ti07-fix-candidate-residual-review-20261216`.
- Base : `main` @ `aabd0535aaa5f845c9394aa13d8b960a3ee2d485`.
- Candidat évalué : branche `m02/ti07-domain-scope-claim-evidence-gate-fix-20261216`, HEAD `0d8b9899a16308bdb3fe651042f6f2618592cb1f`, script `corrected_predicates.py` blob `cb840b19d6f8656ac654b4240ea089568acba37b`, reçu blob `305d252d6332dfcd2d2762cdd79aa60d66e4c1c3`.
- Branche source TI07 inchangée : `m02/ti07-domain-scope-claim-evidence-gate-20261216` @ `380e310eaf4b98c0ed91dac7ad642176bcb8e3a3`.
- Contre-épreuve complémentaire M02 déjà enregistrée : branche `m02/ti07-critical-disposition-shape-challenge-20261216` HEAD `bd086202f595b246bfa5dcaad6af114cc8ee9585`.

## Test prévu et exécution réelle

Commandes :
`python3 -I -m py_compile /mnt/data/ti07-fix-candidate-residual-review.py`  
`python3 -I /mnt/data/ti07-fix-candidate-residual-review.py`

Environnement : CPython 3.13.5 ; Linux 6.18.64 x86_64 GNU/Linux.

- `challenge.py` : SHA-256 `efe41074e409b1644f8702bcc1592b5e8a729c1f90fa4c1df3727e562a2b8722`, blob Git `df7098c38f179630f7ed1826524e24c3a85a8c4e`.
- `run.log` : SHA-256 `b3f28b70611baf5e42c7f489ceb9898e6c8d80ecdedf842bbfe93b27ab6435c6`, blob Git `3b52a38ee30af69bf0809415d9a3f59ee391de8a`.
- Exécution isolée : exit 0 ; `py_compile` PASS ; 4/4 dispositions attendues ; contrôle positif raters humains qualifiés PASS.

**Limite de méthode :** reproducer autonome du `rater_guard()` exact du candidat TI07 épinglé, pas exécution byte-identique de tout le candidat ni de sa suite 26/26. Aucun humain réel, final/holdout, modèle, runtime ou niveau n'est exercé.

## Findings résiduels

1. **Le correctif du garde rater conserve les exceptions de hashabilité.** Il calcule `set(ids)` avant le contrôle `isinstance(i, str)`, puis `set(author_ids)` sans valider le type des auteurs. Un ID de rater liste, un ID auteur dict ou une liste d'auteurs absente provoquent `TypeError`, non un verdict UNKNOWN. Le garde scratch valide tous les types avant les opérations d'ensemble ; les trois cas deviennent UNKNOWN.
2. **La disposition de défaillance critique reste hors du candidat.** Le candidat ne contient que `horizon_guard`, `rater_guard` et `adjudicator_guard`. Il ne rend pas obligatoire le champ booléen `critical_failure` du validateur d'origine. Le finding distinct démontrant qu'un champ absent/non booléen est accepté reste donc non couvert par ce candidat.

Le résultat annoncé 26/26 du candidat est réutilisé sans rejeu et ne couvre pas ces cas. Aucun correctif n'est porté dans la branche du candidat ; cette revue est evidence-only.

## Décision et limites

- `PASS_SCOPE_TI07_FIX_CANDIDATE_RESIDUAL_REVIEW`.
- `FINDING_TI07_FIX_RATER_GUARD_UNHASHABLE_TYPEERROR`.
- `FINDING_TI07_CRITICAL_DISPOSITION_NOT_COVERED`.
- `PARK_FIX_CANDIDATE_REVISION_PENDING` : le candidat actuel n'est pas prêt à adoption sur ces seules preuves.
- La qualification réelle des références, des évaluateurs et des niveaux reste `UNKNOWN`.
- C2 demeure **STOP / NON_EXECUTED**.
- Aucun patch appliqué à la branche TI07 source ou au candidat ; aucun modèle, Hermes, Qwen, runtime, endpoint, réseau, corpus final/holdout, Oracle, Quant, projet réel, permission, service, seuil, coût, activation ou merge touché.
- Aucun `ETAT.md` modifié dans ce commit evidence-only ; consolidation réservée au coordinateur.

