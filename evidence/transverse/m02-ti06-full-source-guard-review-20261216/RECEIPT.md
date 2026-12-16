# Transverse — revue indépendante de la composition TI06

Date : 16 décembre 2026

Verdict : PASS_SCOPE_TI06_SHAPE_GUARD_COMPOSITION / FINDING_TI06_FULL_SOURCE_MIXED_MECHANISM_ACCEPTED / FINDING_TI06_COST_INTEGER_OVERFLOW / PARK_ADOPTION_PENDING_M02_CORRECTION_AND_FOLLOWUP_REVIEW

## Objet et autorité

Revue indépendante et evidence-only du reçu M02 de composition des gardes de forme TI06. M02 reste propriétaire du code, des critères et de toute correction. Cette revue ne vaut ni approbation formelle, ni intégration, ni promotion.

Aucun fichier produit, test maintenu, ETAT.md, PR, branche M02, mandat, permission ou STOP n'a été modifié. Aucun commentaire n'a été ajouté à l'issue #21 : la capacité constatée pour cette surface est la lecture.

## Identités exactes

- Base de cette branche Transverse : main au commit 4fbbea2cc2ca43ab8af93a67d1c401add810330d.
- Cible M02 : branche m02/ti06-full-contract-shape-guard-composition-20261216, commit 95a09c6362f1fbdd7c85c5b3ccd37b7b12d5de7a.
- Reçu M02 : blob 4017dd11f3cb08d1b836b3393f6e3d96a68505e1.
- Probe M02 : blob b6da80109fcc4111f60c8ed4185fdd6fb22d8f6b.
- Log M02 : blob ebf4779baf0639b3002731cd1d0c728a6cec912d.
- Source TI06 : branche m02/ti06-context-cache-memory-evidence-contract-20261216, commit 8974c53e76245f7ddee287c9dbf49cb68de9e79d.
- Source challenge.py : Git blob d6d6b04428c594b593fa32596186c685f57ad604 ; SHA-256 082b9a5e4d214cbae8107a012088784c048d4a1c7a9f5a0f8243501e625b3bb4 ; 10 814 octets.
- Candidat v2 : branche m02/ti06-malformed-run-shape-candidate-v2-20261216, commit 44ee964f297e937e8518c4e155d5e3d04725d911.
- Script candidat v2 : Git blob 50b7118abd7e79166bd5be1214a9332f1dddf66f.

## Vérifications réellement exécutées

Environnement : CPython 3.13.5, Linux 6.18.64 x86_64.

Les octets exacts de challenge.py ont été récupérés par lecture GitHub ; le Git blob SHA-1 et le SHA-256 ont été recalculés et concordent. Les deux gardes de forme de la composition M02 ont été insérées uniquement en mémoire, sans modifier la source ni une branche.

Résultats :
- Régressions source originales : 15/15.
- Mutations adverses originales : 7/7 rejetées.
- Formes malformées supplémentaires : 8/8 verdicts attendus, couvrant run null/liste, baseline null/liste, candidate null/liste, paire doublement malformée et clé supplémentaire.
- Les contrôles d'identité modèle/runtime/prompt et de budget inégal restent actifs.

La portée PASS est limitée à la composition des deux gardes de forme. Elle ne constitue pas une qualification du candidat v2 complet, du produit ou d'un runtime.

## Findings

### F1 — le contrat complet accepte deux mécanismes simultanés

Sur le source TI06 exact, après insertion des deux seules gardes de forme du probe M02 :
- candidate déclarant mechanism=cache avec un objet memory valide ajouté : check_pair retourne PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM ;
- candidate déclarant mechanism=memory avec un objet cache valide ajouté : même verdict PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM.

La source complète rejette bien cache/memory sur la baseline, mais dans la branche cache elle ne refuse pas la présence de memory, et dans la branche memory elle ne refuse pas la présence de cache.

Le candidat v2 exact contient, lui, les deux refus explicites : cache + memory et memory + cache retournent UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED. Ces contrôles ne sont pas présents dans la composition complète du probe M02, qui n'insère que les deux préconditions de type.

Conclusion bornée : le PASS de composition des gardes de forme reste valide ; il ne démontre pas que le comportement mono-mécanisme du candidat v2 est composé dans le contrat complet. Ne pas présenter le test de composition comme une intégration complète du candidat v2.

### F2 — un entier JSON de coût peut faire échapper OverflowError

L'entrée JSON numérique constituée de 401 chiffres (10 puissance 400) est acceptée par json.loads comme int sous la configuration Python testée.

Dans le source TI06 exact, check_run transmet ensuite cette valeur à math.isfinite(cost). L'appel lève OverflowError et l'exception sort de check_run sans verdict structuré.

Le résultat attendu devrait être un verdict déterministe, par exemple BLOCK_NONZERO_EXTERNAL_COST pour cet entier non nul, ou UNKNOWN_COST_ACCOUNTING si la valeur est considérée hors représentation admise. Une correction minimale consiste à traiter les int sans conversion flottante et à réserver math.isfinite aux float, en gardant un retour structuré pour toute entrée non admise.

Ce finding est adjacent à la garde de forme ; il ne doit pas être mélangé au patch v2 sans décision M02.

## Décision et suite

- PASS_SCOPE_TI06_SHAPE_GUARD_COMPOSITION : confirmé dans le périmètre décrit.
- FINDING_TI06_FULL_SOURCE_MIXED_MECHANISM_ACCEPTED : à traiter par M02 dans le contrat complet ou à documenter explicitement comme hors périmètre.
- FINDING_TI06_COST_INTEGER_OVERFLOW : correction/test ciblés à décider par M02.
- PARK_ADOPTION_PENDING_M02_CORRECTION_AND_FOLLOWUP_REVIEW : aucun patch ou adoption à partir de cette revue seule.

M02 conserve la propriété du code et du test maintenu. C2 reste STOP / NON_EXECUTED. Aucun modèle, Hermes, Qwen, backend, cache/mémoire réel, performance, endpoint, réseau, Oracle, Quant, projet réel, service, coût, permission ou activation n'a été exercé ou modifié.

## Limites de reproduction

Le fichier probe.py fourni est un reproducer basé sur git show et nécessite un clone contenant les deux commits source épinglés. Il n'a pas été exécuté comme fichier dans ce tour, faute de checkout local. Les résultats ci-dessus proviennent de l'exécution effective en scratch CPython des octets exacts récupérés par GitHub et re-hachés ; le log distingue cette exécution de la reproduction future par git show.
