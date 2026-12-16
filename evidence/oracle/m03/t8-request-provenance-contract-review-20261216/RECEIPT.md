# M03 — revue de liaison de provenance T8 (DEV, evidence-only)

## Identité et périmètre

- Base main vérifiée avant publication : `9b11db30c6cdfad5f8019d34d11f77419d1a3be0`.
- ETAT main lu : blob `9523070959141fa030c5b9c36a78e3c83e09fdd6`.
- Candidat examiné : PR #99, branche `m03/t8-escalation-protocol-dev-20261215`, HEAD `a1b8c0c180a0661059223985c967eef91091ef9b`, OPEN/DRAFT, non fusionnée.
- Endpoint de revues PR99 : liste vide au contrôle. Aucun avis indépendant revendiqué.
- Cette branche ne contient que le présent reçu ; aucun code produit ni artefact de PR99 modifié.

## Sources exactes relues

| Fichier | Git blob |
|---|---|
| `jarvis/core.py` candidat | `287a1b9677028362e1f81f05ed6c474952ae3080` |
| `jarvis/model.py` candidat | `2e63ce8b891702331a06efe917f0c867a26dc73c` |
| `jarvis/supervisor.py` candidat | `6edd1cd59e49543017f0b1bbe549cd4fc2d7c4de` |
| `tests/test_supervisor.py` candidat | `5de086d0a2a88b1ff8a2855fd8d571ed348b704e` |
| `docs/oracle/m03/03_SFD.md` candidat | `88f0443bf56d3e06ea0972f50dd91e0d9607596a` |
| `docs/oracle/m03/04_STRATEGIE_TESTS.md` candidat | `572cf8d2036bbc4cd0a44f891dcdc7aa097c846f` |

Réconciliation du main depuis le précédent contrôle `750e573d2d42a0fa229253eb722f3e03333820ee` : compare GitHub indique 2 commits en avance, 0 en retard, un seul chemin modifié (`ETAT.md`, +9 lignes). Les sources M03 ci-dessus n'ont donc pas été déplacées par les deux commits main récents.

## Contrôles statiques exécutés

Dix assertions déterministes sur les contenus exacts récupérés par SHA depuis GitHub : **10/10 PASS**.

1. Les blobs source du candidat correspondent aux six pins ci-dessus.
2. `Supervisor.admit_next()` n'a aucun paramètre de demande A.
3. `LocalBackend.propose(candidates)` reçoit uniquement le catalogue ; l'enveloppe transporte configuration et candidats, sans requête A.
4. Le transport modèle sérialise le catalogue `c`, pas une demande source du caller.
5. `validate_escalation` n'accepte que `request`, `reason`, `required_data` ; aucun identifiant de requête, objectif, sujet ou source.
6. La sélection de B est limitée au `tier` de rang maximal construit par le superviseur.
7. Le validateur borne le texte libre mais ne le relie pas à une source de confiance.
8. Le test nominal fournit `"A: external deployment"` comme littéral dans le stub backend.
9. L'événement `ESCALATION_REQUESTED` est attaché à l'identité de la tâche B ; aucune identité A n'y est liée.
10. Le scénario T8 exige bien une demande A hors enveloppe et une alternative B du catalogue courant.

Les premières expressions de contrôle ont produit des faux négatifs de harnais (motifs trop stricts, sans contradiction des blobs). Elles ont été corrigées puis réexécutées sur les mêmes pins ; le résultat final est 10/10. Ce sont des contrôles statiques, pas des tests Python du package.

## Finding

La SFD/stratégie T8 décrit une demande A à valeur élevée hors enveloppe, puis une escalade explicite vers B. Or le chemin candidat ne fournit jamais cette demande au superviseur ni au backend :

- `admit_next(self)` ne reçoit pas A ;
- `propose(candidates)` ne reçoit que B et les autres candidats admissibles ;
- `validate_escalation` accepte un texte A arbitraire, sans identité ni empreinte liée à un appelant de confiance ;
- le test nominal construit lui-même le texte A dans un backend fictif.

Contre-exemple de contrat : le test peut retourner `ESCALATE` avec le texte « A: external deployment » même si aucun appelant n'a présenté cette demande. Le témoin prouve la forme du message et l'admission de B, pas la provenance de A. L'événement final conserve B, mais ne permet pas de retrouver ni vérifier la demande A qui aurait justifié l'escalade.

## Décision

`FAIL_SCOPE_M03_T8_REQUEST_PROVENANCE_BINDING` / `PARK_T8_ADOPTION`.

Ne pas fusionner ni promouvoir PR99 sur cette preuve. La correction minimale devra réutiliser le chemin de demande existant (pas de second contrôleur/file), transmettre une identité/empreinte de demande A émise par un caller de confiance, vérifier sa liaison au contexte/objectif et la conserver dans l'événement d'escalade. Ajouter des cas négatifs « A fabriquée » et « A d'un autre sujet » avant de reprendre la qualification.

## Limites et non-exécution

- Non exécutés : suite complète du package, quatre tests Supervisor ajoutés, deux tests de transport GPT-OSS ajoutés, modèle réel, Oracle, Quant, runtime hôte et projet réel.
- `BLOCK_LOCAL_FULL_SUITE` et `BLOCK_RUNTIME_ACCESS` restent inchangés. Aucun STOP, droit, quota, coût ou admission modifié.
- Aucun patch, rebase, merge ou changement de HEAD PR99/main ; aucun effet partagé.
- Revue source M03 par le titulaire de ce lot uniquement ; aucune revue indépendante GitHub n'est revendiquée.
- T9/T10/T11 et leurs reçus antérieurs sont réutilisés sans rejeu ; ce reçu ne requalifie pas ces familles.
