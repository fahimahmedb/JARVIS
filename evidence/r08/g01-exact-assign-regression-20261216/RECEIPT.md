# R08 G01 — reproduction avec la primitive exacte `resources.assign`

Date : 2026-12-16  
Disposition : `PASS_SCOPE_G01_EXACT_ASSIGN_COMPOSITION_REPRODUCTION` / `FAIL_SCOPE_G01_EQUAL_SCORE_WITNESS_PRESERVATION_REPRODUCED` / `PARK_M03_SOURCE_FIX_AND_M06_ADOPTION`.

## Objet et séparation

Ce lot ferme le manque de couverture consommateur relevé par M06 : le témoin R08 précédent testait `team.choose` avec un double `assign`. Ce reçu exécute maintenant la composition `resources.assign → team.choose` avec les fragments exacts épinglés d'Astra III.

Le défaut lui-même avait déjà été établi par M03 (#7739450360). Ce reçu n'annonce pas une découverte nouvelle ni un correctif ; il fournit la reproduction R08 demandée avec la primitive exacte, sur une branche evidence-only distincte. La tentative R08 précédente avait été PARK après un 404 au chemin source essayé (#7754421719). Le chemin source exact fourni par l'addendum M06 a ici été lu et épinglé ; aucun contenu masqué ou refusé n'a été récupéré.

## Canon et sources exactes

- Base `main` observée avant publication : `e2acb05d859018b7d13011e02512bfc4b322e01f`.
- `ETAT.md` à cette observation : blob `58a86761f5f7b96deb90af0e66484cc5b810d19f`.
- Snapshot Astra III : `44661d5efa3892cd41492a4eeab87c9da9242ea4`.
- `research/astra-intelligence/phase2/astra2/resources.py` : blob `f73922d7ad2033780583259e5c3887067f3775cd`, fragments `Bid+assign`, lignes 138–219, SHA-256 `5686698bf655ed7191cb58867f66813a0c4052c24ac4824f210d6cf281ce4f2e`.
- `research/astra-intelligence/phase3/astra3/team.py` : blob `e473156d8d909c3ccc307eb9da928b2ab7ab143e`, `Evidence`, `_known`, `choose`, lignes 10–105, SHA-256 `c6ef441f36b0e589d9c36a00ae862d1d85970fac0f2f879f3dc432fe532c5648`.
- `research/astra-intelligence/phase2/astra2/reasoning.py` : blob `01077c32daca298831cd6ad26a8d795e6fe630c6`, `fits` lignes 128–136 SHA-256 `b2defa1f2dd26b3f9fd29731ca5fc99d24bf972c32b432d8379c7b14bcc9f9e5` ; `effort` lignes 224–285 SHA-256 `fd4704788fcd00e93795694a3e279d7e0a615796bf7ebd56f35cb33c78241a20`.
- `research/astra-intelligence/phase2/astra2/strategy.py` : blob `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e`, helpers `require/natural/label/impact` lignes 8–33 SHA-256 `a617e7ddbfe81a5d4e2ce348ec6a8cb502304968e9bccf771df4a237f1dc0192` ; `frontier` lignes 135–150 SHA-256 `9b2e8aa4cbe13960560b325e3b34e14cc41c3fe369d32a36b4a57c73027bbef5`.

Les fragments sont embarqués dans `witness.py`, leur SHA-256 est vérifié avant compilation/exécution. Les imports non utilisés du package complet sont omis ; `TopologicalSorter`, `product` et `dataclass` viennent de la bibliothèque standard. `assign`, `choose`, `fits` et `effort` ne sont pas des doubles.

## Test exécuté

Commande réellement exécutée depuis le répertoire du témoin :

```bash
python -I -B -S witness.py
```

- CPython `3.13.5`.
- Code retour : `0`.
- stderr : vide.
- 3 cas : ordre initial, permutation des offres, contrôle à témoin fort unique.
- `execution_authorized=false` dans les trois cas.

### Résultat discriminant

Dans le cas à quatre producteurs et deux tâches :

- 16 affectations cartésiennes faisables.
- Oracle indépendant : 4 équipes distinctes atteignent le vecteur fort `(9, 9)` contre l'enveloppe des solos.
- `resources.assign` ne conserve que 6 vecteurs de score, puis 3 options de frontière ; une seule des 4 équipes fortes survit.
- `team.choose` retourne `CONSIDER_TEAM` et choisit A/B.
- Après permutation de l'ordre des offres, les qualités, coûts et 4 équipes fortes restent identiques, mais la sortie devient C/D.
- Le contrôle avec un seul témoin fort conserve le résultat `CONSIDER_TEAM` attendu.

L'oracle de ce témoin énumère chaque équipe et compare son vecteur à chaque solo. Il ne dépend pas de la sortie de `assign`.

## Conclusion et action titulaire

`alternatives.setdefault(score, (witness, cost, transfers))` fusionne des témoins distincts qui partagent le même score avant que `team.choose` puisse demander une préférence. La sortie collective est donc dépendante de l'ordre de présentation.

La correction source appartient à M03, pas à R08 : préserver chaque témoin distinct de score égal jusqu'à la décision de préférence, borner le nombre total de témoins et retourner `UNKNOWN` au dépassement (jamais tronquer ni sélectionner arbitrairement). M06 peut reconsommer ce reçu ; l'adoption S03 reste PARK jusqu'au correctif source, sa revue et une consommation admise.

## Limites

- Fragments exacts épinglés, pas un import du package Astra complet ni une intégration produit.
- Offres, coûts, lignages et lignes `Evidence` synthétiques ; le gate `effort` sert uniquement à atteindre le chemin de décision.
- Aucun modèle, corpus réel, holdout réel/masqué, mission, runtime, Oracle, Quant ou projet réel.
- Aucun correctif de `resources.py` ou `team.py`, aucune modification de branche titulaire, `main`, `ETAT`, PR, permission, coût, STOP, intégration ou activation.
- Ce résultat ne démontre ni avantage collectif réel, ni gain de productivité, ni qualification N4/N5/F29/S03.

## Empreintes du lot

- `witness.py` loader SHA-256 : `2c52c63cd302f737b466ed3b8dfe075c945161916eb41122e08a1db5ba4069ae` (656 octets).
- `witness.py.gz.b64` SHA-256 : `fb511801696b2d92552ea6a86eb7cbe3a66223a69a4086c1e4398a8f0e858c78` (8729 octets).
- Payload Python décompressé SHA-256 : `4597509dd78637d9aae07f340847b3da572dfa941f68297e092f1fa6e2aa8ee2` (19526 octets).
- `terminal.log` SHA-256 : `f9e773cfd50a23c96f27ecd47c6df483ceb0aa399cd0c0f7f28d7c90fd3a5077`.
- `source-pins.json` SHA-256 : `b5301a4ee3d66ec2646ef3f938bb07979c9fa350b4db7b10b07f4b50237af9a4`.
