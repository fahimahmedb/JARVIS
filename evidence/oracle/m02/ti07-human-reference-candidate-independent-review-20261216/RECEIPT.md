# M02 — revue indépendante du candidat TI07 : préconditions de type et provenance

Date : 16 décembre 2026  
Statut : PASS_SCOPE_TI07_CANDIDATE_NEGATIVE_CHALLENGE / FINDING_UNHASHABLE_IDS_RAISE_TYPEERROR / FINDING_AUTHOR_REGISTRY_MUST_BE_TRUSTED_AND_COMPLETE / PARK_ADOPTION_PENDING_FAIL_CLOSED_GUARD_AND_REAL_REFERENCE_EVIDENCE

## Sujet exact et sources

- Candidat revu : commit `0d8b9899a16308bdb3fe651042f6f2618592cb1f`, branche `m02/ti07-domain-scope-claim-evidence-gate-fix-20261216`.
- Prédicat exact : `corrected_predicates.py`, blob `cb840b19d6f8656ac654b4240ea089568acba37b`.
- Contrat : `docs/oracle/m02/02_BESOINS.md`, blob `2fc4a35ce451dc95433289043df7932acb2cdc74`; `docs/oracle/m02/04_STRATEGIE_TESTS.md`, blob `c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0`.
- Cette revue est un lot evidence-only distinct. Elle ne modifie ni le candidat, ni la branche source TI07, ni le code produit.

## Méthode et exécution

Le script recopie les prédicats `rater_guard` et `adjudicator_guard` du blob exact ci-dessus, puis teste des entrées adverses de type et de provenance. Un wrapper fail-closed minimal est testé séparément comme proposition, non comme patch adopté.

Environnement : CPython 3.13.5, Linux-6.18.64-x86_64-with-glibc2.41.  
Exécution : script compilé puis exécuté dans le noyau Python isolé de cette session via `exec(compile(...))`.  
Script SHA-256 : `e8f76e856a95cf9302d3f638192d44759885b169e26142fad4d6adebc6716be5`.  
Journal SHA-256 : `16edf7a44c033803290425ec48102684caa52567449a2ac611a10b24300782ba`.  
Résultat : 9 cas ; contrôle positif conservé ; contre-exemples reproduits ; wrapper proposé fail-closed sur les types mal formés.

## Findings

1. **ID d'évaluateur non hashable : exception non maîtrisée.** Le candidat calcule `set(ids)` avant de vérifier que chaque identifiant est une chaîne non vide. Un identifiant liste provoque `TypeError: unhashable type: 'list'` au lieu d'un verdict `UNKNOWN`.
2. **ID auteur non hashable : exception non maîtrisée.** Le candidat calcule `set(author_ids)` sans valider les éléments. Une liste d'auteurs contenant un objet dict provoque `TypeError: unhashable type: 'dict'`. Le validateur de paquet source exige une liste non vide, mais n'établit pas à lui seul que chacun de ses éléments est une chaîne ; le cas reste donc pertinent à la frontière du prédicat.
3. **Registre auteur incomplet : précondition d'intégration.** Si `author_ids=[]` est fourni, le prédicat accepte un évaluateur ou un arbitre dont l'identifiant est celui de l'auteur. Le validateur de paquet amont exige une liste non vide, mais le candidat autonome ne vérifie pas lui-même que le registre transmis est complet et digne de confiance. La liaison de ce paramètre doit être démontrée.
4. **SHA de qualification : limite connue, non résolue par ce lot.** Une chaîne de 64 zéros passe le contrôle syntaxique. Cela ne prouve pas une qualification réelle ; le reçu du candidat reconnaît explicitement cette limite. Aucun reçu humain réel n'a été vérifié ici.

## Correction minimale proposée et limites

Avant tout `set()`, valider les entrées : `author_ids` doit être une liste non vide de chaînes non vides ; chaque évaluateur doit être un dict et chaque ID une chaîne non vide ; seulement ensuite tester l'unicité et le chevauchement. À défaut, retourner un verdict `UNKNOWN` structuré, jamais lever une exception. La source amont doit fournir un registre auteur complet et fiable.

Le wrapper local de cette revue rejette les deux cas de types mal formés et préserve le cas nominal. Ce n'est pas un correctif produit, ni une validation complète du candidat.

## Décision

`PARK_ADOPTION_PENDING_FAIL_CLOSED_GUARD_AND_REAL_REFERENCE_EVIDENCE`. Le résultat 26/26 du candidat demeure vrai uniquement pour ses fixtures et cas prévus ; il ne couvre pas les entrées non hashables ci-dessus. La qualité réelle des évaluateurs, l'authenticité des reçus, la séparation effective des personnes et la validité des références senior/expert restent `UNKNOWN`.

C2 demeure `STOP / NON_EXECUTED`. Aucun corpus final/holdout, modèle, Hermes, Qwen, runtime, endpoint, réseau, Oracle, Quant, projet réel, permission, service, coût, activation, merge ou lot masqué/refusé n'a été utilisé ou modifié. Aucun seuil n'a été changé. Aucun APPROVE formel ni qualification intellectuelle réelle n'est revendiqué.
