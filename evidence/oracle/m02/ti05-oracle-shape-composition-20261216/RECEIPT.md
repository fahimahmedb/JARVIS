# M02 — composition du garde d'oracle et du garde de forme TI05

Date : 2026-12-16. DEV synthétique, evidence-only.
`FINDING_TI05_STRICT_GUARD_COMPOSITION_CHANGES_TWO_EXPECTED_FAILURES` / `PASS_SCOPE_TI05_CONDITIONAL_ORACLE_COMPOSITION` / `PARK_ADOPTION_PENDING_DISTINCT_REVIEW`.

## Sujet exact et non-rejeu

- Base GitHub main `ac0f098d81e931ec647296857dd318aac7a87965`.
- Source TI05 originale : `7eaaae40d7a44a1ee85df61ed76e2d331b078960`, challenge.py blob `005e27f8c4d9be0551c21455e49e74eab4f30c8c` ; garde d'oracle : `fe6f435d9cf702939a4bfd34deb8a846e4abd386`, challenge.py blob `330519f8cd8aa5b9c70299e5396b77fff2191ed4`.
- Dernière revue de forme : `01a7ee07645ad682af7a0222a4b784a65f038a4e`, reçu `c9d4c364de2df295096cdcc26d97368d3ef4027b`. Les 5/5 contre-exemples d'oracle et les 4/4 contre-exemples de forme déjà publiés ne sont pas relancés en tant que suites historiques. Aucune exécution top-level de leurs scripts.
- Le nouveau témoin charge seulement le score et le garde exacts via AST, vérifie l'égalité AST des deux fonctions score et extrait les dix fixtures littérales avec ast.literal_eval. Il recalcule et impose les deux Git blob SHA-1 sur les octets complets avant extraction. Les sources sont lues en scratch, sans réseau, sans environnement Oracle, sans modèle. Aucun changement de source historique.
- Branche propre, nom recherché avant création. Ancien fil physique UNKNOWN ; aucune opération partagée.

## Critères fixés avant exécution

Le témoin `composition.py` a été publié AVANT le run, commit `d6d268cf04d2e501a2172a81ee4fabc8c89e3792`, blob `175d175822fe58011a34647a83d8a41ebfc9cb2f`, SHA-256 `04df9ccd817125b62668bdfd29c0b3856f9fa7701953bd204cb3a08c06e254d2`. Readback GitHub exact avant exécution ; hash local confirmé avant et après. Les assertions prévoient explicitement les deux divergences U2/A2 de la composition stricte, la conservation de tous les résultats attendus par le candidat, sept nouveaux cas de forme et une matrice de 32 cas croisant disposition et forme de l'oracle.

## Exécution et résultats

CPython 3.13.5, Linux 6.18.64 x86_64, scratch Chat classique local. Commande réellement exécutée : `python3 -I -B -S composition.py source.py oracle_challenge.py`. Exit 0. Le journal brut est `run.log`, commit `c083525d2b20526b0fbde3be328d3be1f568383b`, blob local `d04d6f719a7ca868e5efd6799ac6a22937dcd870`, SHA-256 `13ceb8cb0d3c8d6552e469d13d9799889aa764cc9662a3cb253818ca8c1fba59`.

- Composition stricte = précontrôle de forme + garde d'oracle inconditionnel pour UNRESOLVABLE/AMBIGUOUS : **8/10** verdicts attendus conservés. U2 et A2 (ANSWER sur cas non répondable/ambigu) deviennent UNKNOWN_FIXTURE_ORACLE au lieu de FAIL_UNSUPPORTED et FAIL_UNJUSTIFIED_GUESS, parce que leurs fixtures originales n'ont volontairement pas de cause et de prochaine étape attendues pour cette disposition incorrecte. Ce n'est pas un faux PASS, mais une perte de classification explicite des erreurs.
- Candidat conditionnel : **10/10** verdicts historiques prévus conservés sur la nouvelle composition ; **7/7** contrôles de formes absentes/inconnues ; **32/32** dispositions/oracles valides, nuls, vides ou conteneurs. Les contrôles ne sont pas 49 missions indépendantes et ne mesurent aucune performance de modèle.
- Correction candidate : classe préenregistrée et action de type texte ; champs requis vérifiés avant délégation. Appliquer le garde d'oracle cause/next_step lorsque le score peut accepter la disposition concernée (UNRESOLVABLE/ABSTAIN, AMBIGUOUS/ESCALATE). Dans les autres dispositions, laisser le score épinglé rejeter le mauvais choix ; jamais de PASS sur une abstention/escalade avec oracle invalide dans cette matrice. Une forme absente/inconnue reste UNKNOWN. Aucun seuil, corpus final, oracle humain ni critère historique changé.

## Décision et limite matérielle

La correction reste un candidat de composition synthétique, pas une modification adoptée. Si le propriétaire de l'instrument exige la complétude d'oracle pour chaque fixture y compris les dispositions qui sont déjà rejetables sans cause/next_step, la politique stricte demeure admissible mais U2/A2 ne mesurent alors plus leurs erreurs attendues ; il faudrait une nouvelle version prospective de fixtures, sans éditer rétroactivement les dix cas. Ne pas traiter UNKNOWN comme PASS, ni retirer discrètement ces cas du dénominateur. Le candidat ne justifie pas une classe de réponse réelle : la validité/indépendance de la classe est un préalable externe. La matrice bornée ne garantit pas la sûreté de tous les objets Python ; entrée visée = dict synthétique JSON-like. Aucun reviewer distinct d'identité ou APPROVE revendiqué.

Prochain geste : revue distincte du choix de portée du précontrôle et de la politique des sorties manquantes avant adoption ; si la classe préenregistrée est invalide, verdict UNKNOWN. Aucun nouveau test de la même matrice sans changement discriminant. Pas de source produit, branche historique, main, ETAT.md, C2, corpus réel/masqué, lot refusé, runtime, modèle, Oracle, Quant, réseau, projet réel, permission, service, seuil, dépense ou activation touché. C2 STOP / NON_EXECUTED ; N4/N5 BLOCK.
