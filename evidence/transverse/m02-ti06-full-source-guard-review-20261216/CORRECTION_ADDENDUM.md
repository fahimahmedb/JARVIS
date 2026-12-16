# Addendum — correction minimale TI06 (scratch-only)

Date : 16 décembre 2026

Verdict : PASS_SCOPE_MINIMAL_TI06_CORRECTION / NO_SOURCE_CHANGE / PARK_M02_ADOPTION_PENDING_OWNER_IMPLEMENTATION

## Correction examinée

Sur le source TI06 exact déjà épinglé dans RECEIPT.md, trois changements minimaux ont été appliqués uniquement en mémoire :

1. Dans la branche mechanism=cache, refuser la présence simultanée de memory avec UNKNOWN_MULTIPLE_MECHANISMS_NOT_ISOLATED.
2. Dans la branche mechanism=memory, refuser la présence simultanée de cache avec le même verdict.
3. Traiter les entiers de coût sans conversion via math.isfinite ; réserver math.isfinite aux float, refuser tout coût non nul et retourner UNKNOWN_COST_ACCOUNTING pour les types/non-finis non admis.

Les deux gardes de forme M02 sont conservées. Aucun fichier du dépôt, candidat M02 ou main n'a été modifié.

## Vérification réellement exécutée

Environnement : CPython 3.13.5, Linux 6.18.64 x86_64.

- Régressions source originales : 15/15.
- Mutations adverses originales : 7/7 rejetées.
- Formes malformées : 8/8.
- Cache + memory et memory + cache : 2/2 refusés.
- Coûts : 6/6 verdicts structurés — entier JSON 401 chiffres non nul BLOCK, entier zéro PASS, float zéro PASS, float non nul BLOCK, float infini UNKNOWN, bool UNKNOWN.

Le résultat démontre uniquement la compatibilité du correctif minimal avec le contrat synthétique épinglé. Il ne prouve ni code produit, ni modèle, ni backend, ni runtime, ni performance.

## Décision

Le correctif scratch est une proposition minimale à transmettre au propriétaire M02. M02 reste seul propriétaire de son code, de son test maintenu et de l'adoption. Aucune modification M02, main, ETAT.md, PR, permission ou STOP. C2 reste STOP / NON_EXECUTED.

Le fichier correction_probe.py est un reproducer basé sur git show. Il n'a pas été exécuté comme fichier dans ce tour faute de checkout local ; le même patch et les mêmes assertions ont été exécutés dans le scratch CPython sur les octets exacts récupérés et re-hachés.
