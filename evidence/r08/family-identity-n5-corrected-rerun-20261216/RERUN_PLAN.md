# R08 — plan gelé de correction N5 (pré-enregistrement inchangé)

Date : 2026-12-16  
Statut : PLAN GELÉ AVANT EXÉCUTION — evidence-only, DEV synthétique.

## Motif

M06 a établi que le runner historique attribue à N5 un score calculé avec N4+namespace, alors que le pré-enregistrement définit N5 = N3 sur le couple `(registry_namespace, label)`. Le résultat historique `2 FN / 1 FP` ne décrit donc pas la méthode pré-enregistrée. M06 rapporte un spot-check N3+namespace à `3 FN / 1 FP`, non reproduit par R08 dans les lots précédents.

## Source et protocole gelés

- Branche source : `support/r08-family-identity-normalization-challenge-20261216`.
- HEAD source : `fffe154dfeac8383e2f82cf1f6aea53679961520`.
- Pré-enregistrement historique, inchangé : `evidence/r08/family-identity-normalization-20261216/PRE_REGISTERED.md`, Git blob `3c1eeeddaff6f745bfe8d92f895bdcf3e0ce4d47`.
- Runner historique, inchangé : `evidence/r08/family-identity-normalization-20261216/family_identity_challenge.py`, Git blob `a404cfec44a17f29ac5d61eeca6e2fcecdd86a5f`, SHA-256 `bdbe476d7c7df769db065dee6d8cdee552d1585e2cf1a417391e8703382de897`.
- Revue consommatrice M06 : `m06/r08-family-identity-correction-consumer-recheck-20261216` @ `637ee94ebef5bedb5b129249fc88013b4719a22f`, reçu blob `3e810eeb53a87cf2d2de45b8de37f3aa9872eb7e`.

## Correction unique

Le runner historique calcule N5 par :
`norm(value, "N4" if method == "N5" else method)`, puis ajoute le namespace.

Le nouveau témoin doit appliquer exactement la définition pré-enregistrée :
`norm(value, "N3" if method == "N5" else method)`, puis ajouter le namespace.

Aucune autre ligne de la matrice, vérité terrain, méthode N0–N4, score, seuil, critère ou interprétation n'est modifiée. Le pré-enregistrement historique n'est ni réécrit ni remplacé. Le nouveau témoin et ce plan constituent un addendum de correction d'exécution.

## Résultat attendu fixé avant run

- N0 : `6 FN / 1 FP`.
- N1 : `5 FN / 2 FP`.
- N2 : `4 FN / 2 FP`.
- N3 : `3 FN / 2 FP`.
- N4 : `2 FN / 2 FP`.
- N5 corrigé (N3 + namespace) : `3 FN / 1 FP`.
- L'écart N5 historique/corrigé est un FN sur le cas U+200B, car N4 retire ce caractère et N3 ne le fait pas.
- Aucun candidat ne satisfait le critère pré-enregistré zéro FN et zéro FP ; décision attendue : `REJECT_TEXT_NORMALIZATION_AS_FAMILY_IDENTITY`.

## Exécution prévue

1. Vérifier les blobs Git et SHA-256 du pré-enregistrement et du runner historiques.
2. Exécuter une seule fois le nouveau témoin corrigé sous CPython 3.13.5 / Unicode 15.1.0, commande `python3 -I -B -S family_identity_challenge_n5_corrected.py`.
3. Capturer l'heure UTC producteur, le compteur monotone, le runtime, la commande, le code de sortie et stderr.
4. Vérifier le diff minimal (seule substitution N4→N3 dans le chemin N5, plus assertions de conformité), le hash du témoin avant/après, les six scores attendus et les assertions.
5. Conserver résultat, terminal et empreintes ; ne pas modifier le pré-enregistrement ou le reçu historique.

## Critères d'arrêt

- PASS de correction uniquement si N5 = `3 FN / 1 FP`, les autres scores restent identiques, le critère zéro-erreur reste rejeté, les assertions passent et les hashes sources concordent.
- FAIL si la correction change une autre méthode, une paire, la vérité terrain ou les critères, ou si les résultats ne correspondent pas aux attentes gelées.
- UNKNOWN si le runtime, les octets source ou le terminal ne peuvent être établis.

Aucun modèle, corpus réel/masqué, holdout, solution, Oracle, Quant, réseau, runtime produit, projet réel, service, credential, permission, dépense, changement de contrat, source Astra, main, ETAT, STOP, C2, activation, merge ou promotion. Le timestamp local sera qualifié de producteur ; aucune attestation externe de l'horloge n'est présumée.

## Frontière

Ce rerun peut corriger l'attribution du score N5 à la méthode pré-enregistrée et reproduire le spot-check M06 sur les neuf fixtures synthétiques. Il ne prouve aucune identité familiale réelle, provenance, custody, indépendance statistique, transfert hors famille ou validité sur corpus réel. M06 reste le consommateur distinct ; M02/M03 restent propriétaires du contrat et de l'identité/provenance.
