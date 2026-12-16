# M02 — revue de consommation du candidat v2 dans la composition TI06

Date : 16 décembre 2026
Verdict : PASS_SCOPE_TI06_MANUAL_SHAPE_GUARD_COMPOSITION / FINDING_PROBE_DOES_NOT_VERIFY_CANDIDATE_V2_CONSUMPTION / PARK_DIRECT_CANDIDATE_INTEGRATION

## Sujet et identités

Revue statique de la preuve de composition TI06, sans modification de source.

- Main courant à la reprise : `e3d24f655bdb141cc1ce22b7dcad832226e2c17e`.
- Branche de composition : `m02/ti06-full-contract-shape-guard-composition-20261216`, HEAD `95a09c6362f1fbdd7c85c5b3ccd37b7b12d5de7a`.
- Probe : `composition_probe.py`, blob `b6da80109fcc4111f60c8ed4185fdd6fb22d8f6b`.
- Journal : `run.log`, blob `ebf4779baf0639b3002731cd1d0c728a6cec912d`.
- Reçu de composition : blob `4017dd11f3cb08d1b836b3393f6e3d96a68505e1`.
- Source TI06 exacte : commit `8974c53e76245f7ddee287c9dbf49cb68de9e79d`, blob `d6d6b04428c594b593fa32596186c685f57ad604`, SHA-256 `082b9a5e4d214cbae8107a012088784c048d4a1c7a9f5a0f8243501e625b3bb4`.
- Candidat v2 : branche `m02/ti06-malformed-run-shape-candidate-v2-20261216`, HEAD `44ee964f297e937e8518c4e155d5e3d04725d911`, script `shape_guard_v2.py` blob `50b7118abd7e79166bd5be1214a9332f1dddf66f`.

## Fait vérifié sur le probe

Le probe épingle et récupère la source TI06 originale via `git show`, puis vérifie son Git blob et son SHA-256. Ensuite il applique deux `source.replace(...)` textuels pour insérer :
1. un précontrôle `isinstance(run, dict)` dans `check_run) ;
2. un précontrôle baseline/candidate dict dans `check_pair).

Le script ne contient ni le commit, ni le chemin, ni le blob du candidat v2 ; il ne charge, n'importe, ne compile et n'exécute pas `shape_guard_v2.py`. Les valeurs candidat v2 présentes dans le journal/reçu ne sont donc pas vérifiées par le probe lui-même.

Le candidat v2 contient davantage que ces deux préconditions : `check_mechanism`, `check_run`, `check_pair`, vérification d'identités et 14 cas. Le probe de composition ne le consomme pas directement. Il reproduit manuellement deux gardes de forme équivalentes dans la source complète, tout en conservant les contrôles de cette source.

## Portée conservée du résultat existant

Le journal producteur, relu au blob exact, rapporte :
- baseline : deux entrées malformées provoquent `AttributeError` ;
- composition manuelle : 15/15 cas source, 7/7 mutations adverses et 8/8 formes malformées passent les attentes ;
- les contrôles model_id, runtime_id, prompt_sha256 et budget inégal restent rejetés.

Cette preuve reste valide pour les deux gardes manuelles ajoutées au contrat complet. Elle ne démontre pas l'intégration directe ni la consommation vérifiée de l'artefact candidat v2. Aucun test n'a été rejoué par ce reviewer.

## Challenge et décision

- Le résultat de composition ne doit pas être interprété comme une intégration du fichier `shape_guard_v2.py`.
- Le statut précis est : PASS scoped pour les deux gardes manuelles source-derived ; UNKNOWN pour la consommation directe du candidat v2.
- La traçabilité du candidat v2 est incomplète dans le probe : son commit/blob ne sont pas épinglés ni recalculés.
- Prochain geste : soit corriger le reçu et nommer explicitement la preuve « composition manuelle équivalente », soit faire évoluer le probe pour récupérer, vérifier et réellement consommer le blob v2 avant de composer ses gardes avec le contrat complet. Exécuter alors la suite complète ; ne pas promouvoir sur la base de la seule preuve actuelle.

## Limites et non-actions

- Branche de composition comparée au main courant : 1 commit ahead / 40 behind, merge-base `fd2dda84aaa7ec82e932d833ec1b0cce52aea3e2`. Evidence-only, non fusionnée.
- Aucun modèle, Hermes, Qwen, backend, cache/mémoire réel, performance, oracle humain, corpus final, holdout, runtime, endpoint, réseau, Oracle, Quant, projet réel, permission, service, seuil, coût ou activation utilisé.
- Aucun source TI06, candidat v2, main ou ETAT.md modifié.
- C2 reste STOP / NON_EXECUTED. Aucune qualification de performance, de contexte réellement servi ou de niveau intellectuel n'est revendiquée.

Revue menée dans un fil M02 distinct. Ce reçu n'est pas une review GitHub formelle ni un APPROVE ; l'identité GitHub du commit reste celle du compte connecté et ne prouve pas à elle seule une indépendance humaine.
