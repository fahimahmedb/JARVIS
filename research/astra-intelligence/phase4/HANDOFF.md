# Astra IV · Passation de travail

Mandat inachevé. La branche de recherche `research/astra-intelligence-phase4` descend de [44661d5](../phase3/HANDOFF.md). Aucun changement externe au répertoire de phase IV. R08, les six titulaires et les trois autres rôles gardent leurs périmètres. Lire [le delta, les cinq raccords, les limites et les mesures](README.md) et [les plans](PLAN.md) avant de poursuivre. Le statut des autres pistes découle toujours de [l’inventaire II](../phase2/INVENTAIRE.md) et de III.

## Reprise autonome

- Comparer la ref distante et locale, contrôler `git diff --check 44661d5 HEAD`, relire le seul delta de main et des branches par rapport à [la coupe](evidence/resume.json) enrichie par le recadrage `f4c015a33d55eaba33e0dae5d721d2738740f29a`. Lire les suites de [#7779499294](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7779499294) en incluant les messages modifiés, puis les PR concernées. C1 relève de M02, M01 et Transverse, C2 reste STOP tant qu’il n’est pas effectivement admis.
- Contrôler les chevauchements par fichier, version et preuve. Aucune nouvelle activation ni commentaire de coordination par Astra. Depuis le présent répertoire, `python3 -I -B check.py` pour la suite rapide. Rejouer les comparaisons plus lourdes seulement si nécessaire. Les coûts sont locaux et les jeux connus.
- Les plans et lots publiés ci-dessous sont ordonnés. En cas de coupure, comparer le dernier commit de la branche à ce fichier avant de démarrer un lot.

| Plan puis résultat | Décision et prochain geste |
|---|---|
| `394c59c016141ed0d84b544825c217dd611770f2` → `63b580abc378f695761b44904cfab4ae8c2200d2` → `d8b582f5e625031c36122871fa1fbfca34f7dbb3` | G01. M03, appliquer le diff sur la copie II, brancher la préférence attestée ou conserver PREFERENCE_REQUIRED. Aucune sélection automatique à égalité. |
| `dfc3a4d2ba086e5bc9af295e01f612f9754a9e08` → `4c1f4d1f723841f4561e50b445698a5ac103b823` | E03. M06, établir si le bilan des incidents doit rester exhaustif. Dans ce cas ne jamais écourter. Sinon vérifier la connaissance prospective de toutes les caractéristiques. Frontières positives PARK. |
| `cae78b6444cc1e95258b24614d53a2c0960fe3ff` → `a4c07e2f90590c92a15f853f16b58469ab1abb9b` | H/I. R08 et M02, prouver l’identité des unités et la provenance indépendante des tirages avant tout rapport. Coût hétérogène hors domaine. |
| `dfa1287e151015584d8f6db0a2f7e732d66da836` → `1fc39fbd407e57eb28821f4605ade71e77b58067` | S08/S10. M03, vérifier la matrice des transitions avec les contraintes effectivement observées et un engagement de maintien toujours possible. Sinon UNKNOWN. |
| `ceadcffb38a066eac251f5b2d3a7e63a8a11658b` → `2cbefc271885fa83f6db8cb259eccb335ed0e1ab` → `bd8a55e6959ef06c6a8fe572e04bc316cbd244c9` | B02. M03 et R09, vérifier les fréquences réelles des graphes denses et en éventail avant de choisir le routage. Études appariées acquises. D01 a consommé le diff en DEV uniquement. |
