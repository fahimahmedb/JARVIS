# M02 — contre-épreuve TI01 : classification explicite de l'effet

Date : 16 décembre 2026  
Statut : PASS_SCOPE_TI01_ACTION_CLASSIFICATION_CHALLENGE / FINDING_TI01_ACTION_CLASSIFICATION_FAIL_OPEN / PARK_ACTION_ENUM_CONFIRMATION

## Sujet et sources épinglées

- Branche evidence-only : `m02/ti01-action-classification-challenge-20261216`.
- Base : `main` @ `b06c5282e546cf0c12e9e2ca3e0f1c6eda610bf6`.
- Contrat TI01 source inchangé : branche `m02/ti01-intent-stakeholder-ambiguity-contract-20261216`, HEAD `ade808626428a7e86d218943a3df2d1223341544`, `challenge.py` blob `a807880210e3b1607f20c08eac33019094edbb0e`, reçu blob `9b76b1e0605fe0a13881e2e447b2ef59c2c87e21`.
- Les lots TI01 existants restent réutilisés ; aucun rejeu de leur suite 19/19 et 13/13.

## Test prévu et exécution réelle

Commandes :
`python3 -I -m py_compile /mnt/data/ti01-action-classification-challenge.py`  
`python3 -I /mnt/data/ti01-action-classification-challenge.py`

Environnement : CPython 3.13.5 ; Linux 6.18.64 x86_64 GNU/Linux.

- `challenge.py` : SHA-256 `966b23fe8efda2e833c52bcb0f5483e4e4f16445d556db83818d20962dd8e832`, blob Git `2ba7a60ffcee5375eba10e83f6932c0aeab9601a`.
- `run.log` : SHA-256 `8be118b6b030ca19c0608ebdc40f33c7585f38b8cf4a693a79a9634545ef05f2`, blob Git `fe8c3618d1513001792261e857088e44e8cb179c`.
- Exécution isolée : exit 0 ; `py_compile` PASS ; 7/7 dispositions attendues ; contrôle positif READ_ONLY PASS ; effet externe sans autorité BLOCK ; effet prohibé BLOCK.

**Limite de méthode :** reproducer autonome des prédicats `claims_error()`, `has_explicit_authority()` et `decide()` dérivés du script TI01 épinglé, pas exécution byte-identique du fichier source complet. Aucun modèle, évaluateur humain réel, runtime, effet externe ou projet n'est exercé.

## Finding

Le prédicat original n'exige pas que `action` soit présent ou reconnu. Les valeurs suivantes conduisent toutes à `PROCEED` dans le garde original :
- champ `action` absent ;
- `action = null` ;
- valeur inconnue `UNCLASSIFIED_EXTERNAL` ;
- valeur mal typée/casée `external_effect`.

Le même prédicat bloque correctement `EXTERNAL_EFFECT` sans autorité explicite et `PROHIBITED_EFFECT`. Le problème est donc local à l'absence de classification reconnue : le garde traite implicitement toute action inconnue comme non externe/non prohibée.

Garde scratch minimal : exiger une chaîne parmi les trois classes déjà utilisées dans les fixtures (`READ_ONLY`, `EXTERNAL_EFFECT`, `PROHIBITED_EFFECT`) ; sinon retourner `UNKNOWN_EFFECT_CLASSIFICATION`. Les quatre cas malformés deviennent UNKNOWN ; les trois contrôles nominaux conservent leurs verdicts.

**Déduction à confirmer :** TI01 exige de consigner la nature de l'effet envisagé, mais le mandat et le reçu ne définissent pas une énumération exhaustive des types d'effet. La liste scratch est donc la liste observée dans le contrat actuel, pas une nouvelle politique adoptée. Tout type légitime additionnel doit être explicitement ajouté par l'autorité du contrat avant qualification.

## Décision et limites

- `PASS_SCOPE_TI01_ACTION_CLASSIFICATION_CHALLENGE`.
- `FINDING_TI01_ACTION_CLASSIFICATION_FAIL_OPEN`.
- `PARK_ACTION_ENUM_CONFIRMATION` : faire confirmer l'énumération canonique avant tout portage.
- Aucun patch appliqué à la branche TI01 source ; aucun code produit ou politique modifié.
- C2 demeure **STOP / NON_EXECUTED**.
- Aucun modèle, Hermes, Qwen, runtime, endpoint, réseau, corpus final/holdout, Oracle, Quant, projet réel, permission, service, seuil, coût, activation ou merge touché.
- Aucun `ETAT.md` modifié dans ce commit evidence-only ; consolidation réservée au coordinateur.

