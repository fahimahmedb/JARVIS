# R08 — pré-enregistrement du challenge d'identité familiale

Date : 2026-12-16  
Rôle : R08 — Expérimentateur intellectuel  
Base canonique : main @ e3d24f655bdb141cc1ce22b7dcad832226e2c17e  
Périmètre : preuve DEV synthétique, evidence-only.

## Question

Une normalisation textuelle de `Episode.family` peut-elle remplacer une identité familiale canonique issue d'une source de confiance, tout en détectant les alias et en évitant les collisions entre familles distinctes ?

## Faits de départ épinglés

- Astra II `astra2/evidence.py` : blob `137383196ff4c4dc61f27bf937859edf06decdf5`. `Episode` porte `origin: str` (commenté « independent parent, not attempt id ») et `family: str`. `validate_episode` ne contrôle que le type et le prédicat générique `label`.
- Dans `transfer`, le code rejette un `origin` déjà vu et une famille présente dans discovery, mais ne tient pas de set des familles déjà rencontrées dans le holdout.
- Le candidat R08 combiné publié sur `support/r08-mixed-cohort-combined-composition-20261216` @ `3decad81644b7a81b84af14bbef7fe82922a19c1` ajoute une unicité de chaîne exacte ; son témoin rapporte 8/8 PASS et conserve le contre-exemple `holdout-family` / `HOLDOUT-FAMILY`.
- Le contrat prospectif M02-TI demande des partitions par famille, mais les éléments consultés ne définissent ni namespace d'identité, ni registre canonique, ni gardien/custody vérifié.

## Hypothèses falsifiables

- H0 : au moins une normalisation déterministe des libellés peut reconnaître les alias pertinents sans fusionner des identifiants distincts.
- H1 : les normalisations textuelles bornées ne peuvent pas satisfaire simultanément les contrôles d'alias et de collision ; le libellé ne peut donc pas servir de preuve d'identité familiale.
- Même si H0 survit à la matrice, cela ne prouvera ni provenance, ni custody, ni indépendance statistique réelle.

## Matrice synthétique fixée avant exécution

Paires réputées appartenir à la même famille dans le seul fixture :
1. alias ASCII de casse ;
2. Unicode composé / décomposé canoniquement ;
3. caractères de compatibilité pleine largeur ;
4. insertion d'un caractère zero-width U+200B ;
5. homoglyphe latin / cyrillique ;
6. alias sémantique arbitraire sans relation lexicale.

Contrôles réputés être des familles distinctes :
7. deux identifiants opaques distincts dans un namespace explicitement sensible à la casse ;
8. même libellé local dans deux namespaces de registre distincts.

Contrôle positif : identifiant strictement identique dans le même namespace.

## Méthodes comparées

- N0 : égalité exacte.
- N1 : `strip + casefold`.
- N2 : `strip + NFC + casefold`.
- N3 : `strip + NFKC + casefold`.
- N4 : N3 avec suppression explicite de U+200B (contrôle de patch local, pas une règle Unicode générale).
- N5 : N3 sur le couple `(registry_namespace, label)`.

Une méthode ne sera considérée compatible avec la matrice que si elle a zéro faux négatif sur les alias réputés identiques et zéro faux positif sur les familles réputées distinctes. Les paires et leur vérité terrain sont des fixtures synthétiques déclarées, pas des observations de corpus.

## Exécution prévue et décision

Commande : `python3 -I -B -S family_identity_challenge.py`, CPython local, sans réseau ni modèle. Vérifier les résultats pour chaque méthode, conserver la matrice complète, et faire échouer le run si les contrôles de calcul ou de déterminisme échouent.

Si aucune méthode ne passe, décision : `REJECT_TEXT_NORMALIZATION_AS_FAMILY_IDENTITY`. Proposer uniquement comme contrat à M02 : identité opaque et stable `(registry_namespace, family_id)` assignée par un gardien indépendant dans un manifeste versionné/immuable ; `origin_id` demeure distinct ; assignation d'une famille entière à une seule partition ; déduplication/agrégation au niveau de l'unité statistique pré-enregistrée. Si manifeste, gardien, provenance ou custody manquent : `UNKNOWN/BLOCK`, pas de p-value ni de claim de transfert familial.

R08 ne gèle pas le contrat M02, ne change aucun seuil, ne touche pas aux sources Astra, au consommateur, au corpus, aux critères, aux permissions, à Oracle, Quant, aux services ou aux STOP. Aucun corpus F7, holdout masqué, solution ou oracle final n'est consulté, créé ou utilisé.
