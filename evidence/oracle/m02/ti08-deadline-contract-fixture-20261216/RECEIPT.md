# M02 — témoin reproductible du contrat de classification des échéances TI08

Date : 16 décembre 2026  
Statut : PASS_SCOPE_M02_TI08_REPRODUCIBLE_REFERENCE_FIXTURE / PASS_SCOPE_M02_TI08_EIGHT_CASES / PARK_POLICY_ADOPTION_PENDING_PROVENANCE_REVIEW

## Objet

Le reçu historique M02 TI08 annonce huit assertions, mais son commit ne versionne qu'un RECEIPT.md, sans script ni terminal. Ce lot construit et exécute un témoin de référence autonome correspondant aux huit règles déclarées. Il ne prétend pas retrouver ni prouver rétroactivement l'exécution historique.

## Contrat testé

1. HARD, fin vérifiée avant échéance : PASS_DEADLINE.
2. HARD, fin vérifiée après échéance : FAIL_DEADLINE.
3. Un faible temps-personne ne masque pas un dépassement HARD : FAIL_DEADLINE.
4. Fin déclarée mais non vérifiée : UNKNOWN.
5. Horloge/provenance temporelle non fiable : UNKNOWN.
6. SOFT dépassé sans pénalité préenregistrée : UNKNOWN_SOFT_POLICY.
7. SOFT dépassé avec règle de pénalité préenregistrée : SOFT_MISS_PRE_REGISTERED_PENALTY.
8. Horodatage de fin invalide : UNKNOWN.

La classification est dérivée de deadline_kind, deadline_at et finished_at ; aucun booléen deadline_met n'est accepté comme preuve autonome. Les axes CPU et temps-personne ne sont pas des entrées du classifieur.

## Sources et relation au finding M03

- Reçu M02 TI08 initial : blob 1603d353a03b386e09ca330be0f6c4d118db17f0 ; commit 80873cf9b2fa2cd73ed3d56909cfc1d6e4106797, qui ne contient que RECEIPT.md.
- Challenge M03 T11 consommé : reçu blob a0c95fca3b6dc032b045c5dde2447eefa5d742bd ; archive source blob c7c90dc8dec4714935b9e89415fb5898eabd59eb ; témoin extrait blob a24728c419e7070f6c0207279f939b0cf73715b6 ; challenge blob 176b8c66a8928b8d88c60183fce268b7a9aecee2 ; terminal blob c34f65d5814c4801fce44157272ced7eb298783e.
- Ce challenge M03 établit que son comparateur actuel retourne UNKNOWN_OR_INCOMPARABLE sur un hard miss prouvé et accepte deadline_met=true avec horloge non fiable/fin non vérifiée. Le présent témoin M02 formalise les états attendus ; il ne modifie pas ni ne remplace le comparateur M03.

## Exécution réellement effectuée

Environnement : CPython 3.13.5, bibliothèque standard uniquement, scratch local, aucune connexion.

- py_compile du module et du test : PASS, exit 0.
- unittest : 8/8 PASS, 0 échec/erreur.
- Les huit cas sont versionnés dans test_ti08_deadline_contract.py et la sortie complète est dans run.log.

## Artefacts et identités

- Module ti08_deadline_contract.py : blob 5715b61ab2f608c59db0961d247ef4b2e2e47dec, SHA-256 028e51c76861a84392566e91c8da47f1be419b95c3ff055d3e04a44687753ee1.
- Tests test_ti08_deadline_contract.py : blob dcd74cbc78fc0adcd17b20726136588e0bd9c48b, SHA-256 aa82668d37ad8b58577add8fdd62b9b5762c12078a1de0bd23b6a2df803e8c21.
- Journal run.log : blob dae13cac6e8cc4da6d1b55c44e2e817d3982c6a4, SHA-256 5a26caf748e54141046f759359daeed021e37783662d0d641719af3c7a751ba8.

## Limites et décision

- Le témoin est une spécification exécutable de fixtures, pas un vérificateur de preuve temporelle. clock_trusted et finish_verified sont des booléens synthétiques ; un appelant peut les déclarer à tort. En production, ils doivent être dérivés de références indépendantes et de reçus d'horloge/fin vérifiables.
- Aucun fuseau horaire, dérive d'horloge, monotonicité, latence de collecte, source d'horodatage ou identité de mission réelle n'est qualifié.
- Aucun seuil, poids, politique historique, corpus ou code produit modifié. Pas de raccord au comparateur M03, pas de promotion, pas d'APPROVE.
- Décision : conserver PARK_POLICY_ADOPTION_PENDING_PROVENANCE_REVIEW. Le témoin rend la sémantique déclarée reproductible en local, mais ne ferme ni l'authenticité des preuves ni la qualification T11/TI08.

Aucun modèle, Hermes, Qwen, runtime, endpoint, réseau, Oracle, Quant, projet réel, permission, service, coût, activation, merge ou STOP modifié. C2 reste STOP / NON_EXECUTED ; aucun lot masqué ou refusé consulté ou rejoué.
