# M03 — consommation du témoin M02 TI08 pour T11

Date : 16 décembre 2026  
Statut : `PASS_SCOPE_M03_T11_TI08_REFERENCE_CONSUMPTION` / `PARK_T11_CLASSIFIER_ADOPTION_PENDING_QA_ORACLE_FREEZE_AND_PROVENANCE`

## Portée

Réconcilier le nouveau témoin de référence M02 TI08 avec les deux reçus M03 T11 déjà existants, sans rejouer leurs tests et sans modifier le comparateur, la stratégie, les seuils ou les permissions.

Ce reçu ne qualifie ni le produit, ni une horloge réelle, ni une fin de mission réelle. Il ne lève aucun STOP.

## Canon vérifié au départ

- `main` : `31023f8ddf448fc22222b5a16a991926a0ac52c6` — commit M06 documentaire, ajout d'un seul reçu sous `evidence/m06/`.
- `ETAT.md` : blob `a0892849511b4dda4d782327cd6ab8a9154a5446`.
- `MANDAT.md` : blob `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`.
- `AGENTS.md` : blob `cc8adf9ab5ba620f242f64898aee50464778d1fc`.
- SFD M03 : blob `99a8fec59204f49cb4bcb69516afae1b39f4db23`.
- Stratégie de tests M03 : blob `e03be74f55af497bd16dfaa9f65863d69dd3bea7`.

Le rôle actif est M03 « autonomie sans chat, ressources dédiées ». Les anciens profils de coordinateur/BA/QA sont historiques ; aucune coordination hiérarchique n'est réactivée.

## Sources exactes consommées — sans rejeu

### M03 T11 — comparabilité du coût humain

- Commit : `461557c6e609a067480b01bae1720b6128f53a4b`.
- Reçu : blob `0f946f9ba0884f560c40f5fd6a677adbfc2e5dee`.
- Archive : blob `c7c90dc8dec4714935b9e89415fb5898eabd59eb`.
- Témoin : blob `a24728c419e7070f6c0207279f939b0cf73715b6`.
- Terminal : blob `150561e52c3d3ca0cae91956c580374896a94f30`.
- Résultat déclaré : 7/7 tests sur fixture synthétique. Le reçu distingue le temps-personne (union des intervalles par acteur : OWNER 90 s, REVIEWER 60 s, total 150 personnes-secondes) du temps mur (90 s). Aucune mesure humaine réelle ni complétude indépendante des intervalles n'est démontrée.

### M03 T11 — challenge consommateur des échéances

- Commit : `c2bc1938795f192a3bbb605b76912668b6241bf2`.
- Reçu : blob `a0c95fca3b6dc032b045c5dde2447eefa5d742bd`.
- Challenge : blob `176b8c66a8928b8d88c60183fce268b7a9aecee2`.
- Terminal : blob `c34f65d5814c4801fce44157272ced7eb298783e`.
- Résultat déclaré : 2/2 contre-exemples, CPython 3.13.5, exit 0. Le reçu constate que le comparateur M03 consomme le booléen `deadline_met` sans lier `deadline_kind`, `deadline_at`, `finished_at`, `clock_trusted` et `finish_verified`. Un hard miss pourtant déclaré prouvé n'est pas classé `FAIL_DEADLINE`, et un `deadline_met=true` est accepté avec horloge non fiable et fin non vérifiée.

### M02 TI08 — nouveau témoin de référence reproductible

Branche evidence-only : `m02/ti08-deadline-contract-fixture-20261216`, HEAD `2e60fe77a2b67d5dc7b495aae8cc15301e893ec5`.

- Reçu : blob `37ddabd6a2066a114834e1f2a5a02c289fcee33d`.
- Module : blob `5715b61ab2f608c59db0961d247ef4b2e2e47dec`, SHA-256 `028e51c76861a84392566e91c8da47f1be419b95c3ff055d3e04a44687753ee1`.
- Tests : blob `dcd74cbc78fc0adcd17b20726136588e0bd9c48b`, SHA-256 `aa82668d37ad8b58577add8fdd62b9b5762c12078a1de0bd23b6a2df803e8c21`.
- Journal : blob `dae13cac6e8cc4da6d1b55c44e2e817d3982c6a4`, SHA-256 `5a26caf748e54141046f759359daeed021e37783662d0d641719af3c7a751ba8`.
- Journal relu : CPython 3.13.5, `py_compile` exit 0, `unittest` 8/8 PASS. Aucun test n'a été rejoué par ce lot.
- Compare à `main@31023f8ddf448fc22222b5a16a991926a0ac52c6` : 4 commits ahead / 5 behind ; exactement quatre fichiers ajoutés, tous sous `evidence/oracle/m02/ti08-deadline-contract-fixture-20261216/`. Aucun code produit ou changement de seuil.

Le témoin formalise : HARD vérifié avant = `PASS_DEADLINE`, HARD vérifié après = `FAIL_DEADLINE`, faible temps-personne ne masque pas un retard dur, preuve de fin/horloge insuffisante ou horodatage invalide = `UNKNOWN`, SOFT sans pénalité préenregistrée = `UNKNOWN_SOFT_POLICY`, SOFT avec règle préenregistrée = `SOFT_MISS_PRE_REGISTERED_PENALTY`.

## Challenge de la référence M02

La référence est une spécification exécutable de fixtures, pas un vérificateur de preuve temporelle :

1. `clock_trusted`, `finish_verified` et `soft_penalty_preregistered` sont des booléens synthétiques fournis à la fonction ; ils ne sont pas authentifiés ni liés à une source indépendante.
2. Le module calcule `missed = finished_at > deadline_at`. L'égalité est donc traitée comme non manquée par le code, mais aucun des huit tests ne couvre `finished_at == deadline_at`. Cette convention reste à geler, pas à promouvoir implicitement.
3. Les nombres ne portent pas de contrat de fuseau, d'unité, de source d'horloge, de dérive, de monotonie, de latence de collecte ou d'identité réelle de mission.
4. Le booléen de pénalité souple n'est lié à aucun identifiant/version/hash de politique préenregistrée.

Le témoin M02 ferme le manque de reproductibilité de la référence déclarée ; il ne ferme pas la provenance des preuves temporelles et ne corrige pas le consommateur M03.

## Décision

- `PASS_SCOPE_M03_T11_TI08_REFERENCE_CONSUMPTION` : identité des quatre blobs M02, du reçu, du test et du journal réconciliée avec le HEAD de la branche evidence-only ; reçus M03 T11 existants réutilisés sans rejeu.
- `PARK_T11_CLASSIFIER_ADOPTION_PENDING_QA_ORACLE_FREEZE_AND_PROVENANCE` : ne pas brancher le booléen ni le classifieur de fixture directement dans le produit.
- Aucun patch produit, test rejoué, seuil, politique, corpus, holdout ou oracle final créé.
- Aucun modèle, Hermes, Qwen, runtime, endpoint, Oracle, Quant, projet réel, permission, service, coût, activation, C2 ou STOP modifié.

## Prochaine action admissible

Faire geler par BA/QA, avant toute nouvelle observation, le contrat exact T11 : HARD/SOFT, pénalité éventuelle préenregistrée, convention d'égalité, unité/base temporelle, source d'horloge, preuve de fin, identité mission/run et provenance indépendante. Ensuite seulement, raccorder la classification au comparateur T11 existant et tester les trois issues sans créer de second moteur. Le temps-personne, le temps mur, la valeur finale, le rework et les échéances restent des axes distincts.

## Collision / continuité

PR104 `docs(M03): consolidate T5 T7 and T10 boundary receipts` reste OPEN/DRAFT, branche ETAT-only ; aucun fichier ETAT n'est modifié ici afin de ne pas créer un second delta concurrent sur le même artefact. L'activité physique du précédent chat M03 reste UNKNOWN ; aucun transfert exclusif ni quiescence n'est revendiqué.
