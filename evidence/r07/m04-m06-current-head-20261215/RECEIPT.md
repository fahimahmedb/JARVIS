# R07 — M04 → M06 : composition fonctionnelle sur sources courantes

Date : 2026-12-15  
Statut : `PASS_SCOPE_R07_M04_M06_FUNCTION_SLICE_DEV_ONLY`  
Suite : `PARK_FULL_E2E`

## Canon et concurrence

- HEAD `main` au moment du test : `ab678117496213582fa96b401d9023ec11493657`.
- Au contrôle final, `main` est `21bea668bde75ae85fdb42f1de5b0aac32fff471`. Le seul commit entre ces deux HEAD est documentaire et ne modifie que `ETAT.md` (compare : ahead=1, behind=0). Les blobs de code listés ci-dessous sont inchangés.
- Blob `ETAT.md` au HEAD testé : `5810c7f4763e665624d2cdc06dd4a8b8643dbae0`. Blob courant observé ensuite sur `main` : `99730539672835849f59e10f4eb7c9588e011ad2`.
- La branche de preuve est `support/r07-m04-m06-current-head-20261215`, basée/avancée sans force jusqu'au HEAD testé `ab678117...`. Aucun fichier produit ni ETAT n'a été modifié sur `main`.
- PR73, PR74, PR75 et PR81 sont fermées/mergées ; leurs merge commits sont des ancêtres de `main`.
- Dernier terminal R07 enregistré dans l'issue #21 observé lors de la reprise : commentaire `7736129306`, branche `support/r07-acquisition-window-7735781186`. Il concerne un autre lot. Aucun terminal R07 plus récent n'a été retrouvé dans les commentaires consultés. Cela ne prouve pas l'arrêt du chat précédent : son activité réelle reste `UNKNOWN`.

## Sources épinglées

- `MANDAT.md` : `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`
- `AGENTS.md` : `60aacdfab4617ce65fbb07360c2ab221e604d411`
- `roles/r07-integration-fonctionnelle.md` : `0cf06cb40f7456ce5ca2d4ba09b0d61eb9e7addd`
- `skills/project-recovery/SKILL.md` : `b5b5f4f59aa571f608dcbfe17463d9213db35b93`
- `skills/autonomous-execution/SKILL.md` : `6526a7bc85715769e71dd272d4ef3f4222218a73`
- `skills/development/SKILL.md` : `b33fb93f5ab4cd12d6f57a8d1fff6aa73adeaa73`
- `skills/security/SKILL.md` : `0725171b9e5cc59bcd9fc8a9f48c7c476831e837`
- `skills/testing/SKILL.md` : `367d240f8b387cf30373a43a514206d7c4d6fc39`
- `skills/delivery/SKILL.md` : `a0715e5cfbfb428af0b6846b4f65c72ce7d5c634`

Code exécuté sous forme de tranches de fonctions copiées depuis ces blobs courants :

- `jarvis/core.py` : `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`
- `jarvis/memory.py` : `74fe8113f3512d58450d3342d33ed8cdaebd8d56`
- `jarvis/hermes_document.py` : `e77afaed5b0722eb708af82a577d1851cda19d8b`
- `tools/m06_l10_native_find_dev.py` : `b378c99e4814f1982f9f681756fd27730f98653a`
- `tools/m06_l10_transferred_receipt_dev.py` : `e494599e204e6dbd5f1a30ae8210a467f2412a6a`
- `tools/m06_l10_receipt_dev.py` : `c6dad37397d7aa2853b3b05822baff6bb5d619f8`
- `tools/recovered_skill_guards.py` : `33bf7ffaeac5e7147f5584022d64919c3bed4c21` (helper de citation remplacé par un stub de test).

## Test réellement exécuté

Commande : `/opt/pyvenv/bin/python -I -S -B witness.py`  
Runtime : Python 3.13.5 · PID 770 · code retour 0.

Résultats :

1. Frontière UTF-8 canonique sur deux pages : PASS. Première page de 16 383 octets ; la seconde commence par `é`, caractère UTF-8 de deux octets.
2. Coupes complètes mais sous-remplies : trois pages d'entrée sont normalisées par M04, puis reconstruites indépendamment par M06 en deux pages canoniques : PASS.
3. Recherche simple `find` : PASS.
4. Recherche multiple ordonnée `find_many` avec deux requêtes et citation liée à la requête sélectionnée : PASS.
5. Cinq contre-exemples : projection falsifiée, citation absente de l'extrait, autorité périmée, révocation pendant le transfert, page altérée : tous refusés avec le code attendu.

Le reçu conserve `claim_status=UNKNOWN` et `authority_granted=false`.

## Limites — ce que ce test ne prouve pas

- Il s'agit d'une composition DEV synthétique de fonctions copiées depuis les blobs épinglés, pas d'un import/test de tous les modules du dépôt.
- Le lecteur et le callback `is_current` sont des fixtures.
- Le contrôleur M04 réel, le contrôleur natif M03, le registre natif, l'acquisition Git réelle et le runtime Hermes/Qwen ne sont pas exécutés.
- Le helper externe `verify_bound_quote` de `recovered_skill_guards.py` est stubé ; les fonctions M06 de reçu, transfert et vérification de recherche sont exécutées.
- Aucun projet réel, secret, accès réseau, installation, activation ou dépense.
- Ce n'est ni une recette OWNER, ni une promotion, ni une preuve E2E.

## Décision et prochain geste

- `PASS` uniquement pour la tranche fonctionnelle M04 résultat → M06 vérification/transfert/reçu, sur fixtures DEV.
- `PARK` du parcours complet jusqu'à admission explicite des composants contrôleur/registre et du runtime par leurs propriétaires, puis fenêtre de recette avec reviewer distinct.
- Aucun STOP levé ; aucune demande bloquée ou masquée rejouée.
- Aucun changement de code, aucune PR, aucun changement de `ETAT.md` ou de `main`. Seuls les artefacts de preuve de cette branche support ont été écrits.
- La fin d'activité du chat R07 précédent n'est pas constatée ; statut toujours `UNKNOWN`.

## Artefacts et intégrité

- `evidence.json.gz.b64` : base64 d'une archive gzip JSON contenant `witness.py` et `terminal.log`.
  - gzip brut : 7 911 octets, SHA-256 `214de49cb9d14b20658c077fb3e4d9b13fd49f640195d6c469d9071746c80d53`
  - fichier base64 : 10 549 octets, SHA-256 `88f6cd556e299f6a4b8d474ad45d9216d984eb47050166b5fe0a0c12562df04f`, Git blob `e0cde21d090d64e4b8c90066ceeaac330c38f446`
  - `witness.py` : 26 949 octets, SHA-256 `2ed4b181cc234ba2d63f7b36bbecde9af95d8d3f5124e0bcd41c469242c4c113`
  - `terminal.log` : 627 octets, SHA-256 `86f2829359c4ac7c412fef1e1c94fcb16f4be146fa300ad77aa36a7eeaeff3ee`, Git blob `731b7e2208130e7bb95a9b4daf616001a1c45435`
- L'archive a été décodée et relue localement ; les deux membres ont été comparés octet pour octet aux fichiers de travail avant publication.
