# Fonctions apprises dans le chat Oracle · 23 décembre 2026

Le propriétaire envoie une commande dans le chat. Le service construit une expression arithmétique à partir d’exemples, vérifie les contrôles réservés et l’active dans le profil courant. Le texte de la formule et ses exemples sont conservés dans SQLite et liés au reçu de la demande par une empreinte. Les demandes ultérieures retrouvent le programme par son nom.

## Essai reproductible

Envoyer les lignes séparément. Chaque triplet donne x, y et le résultat attendu. Garder au moins deux cas nouveaux après la barre verticale. Les exemples et contrôles doivent porter sur des couples distincts.

```text
/apprendre charge 0,0,2 1,0,4 0,1,1 1,1,6 | 3,2,24 4,1,21
/calcul charge 5 7
/formules
/retirer charge
```

Le résultat attendu est 110. Après retrait, le calcul est refusé. L’historique subsiste. Les sessions du même profil partagent les fonctions. STOP les désactive. Le nom doit commencer par une lettre minuscule et contenir au maximum 24 lettres minuscules ASCII, chiffres ou traits de soulignement. La limite est de 24 fonctions actives. Les nombres saisis et les coefficients sont entiers, de valeur absolue au plus un million.

## Preuves et limites

- Le [synthétiseur](../../../deploy/conversation/learning.py) résout exactement les coefficients de a + bx + cy + dxy à partir du premier groupe. Le second groupe sert uniquement au contrôle. Les exemples contradictoires ou insuffisants sont rejetés. Un interpréteur restreint lit les expressions. Il ne dispose ni d’appels de fonctions ni d’import ni d’accès aux fichiers. Un nom actif ne peut être écrasé.
- Le contrôle a porté sur deux sessions HTTP authentifiées du Mac et le service Oracle. Quatre exemples et deux contrôles ont conduit à la formule 2 + 2x − y + 3xy. La deuxième session a obtenu 110 pour (5,7), avec le même identifiant de leçon, puis a retiré la fonction de recette et constaté son absence. Aucun appel Qwen pour ces opérations. Empreinte du programme et des données `ddfea32df8805322be656674189fb698658cb546009f6e0a0f3373e86b552d05`.
- 27 tests Python réussis en local et sur ARM. Depuis le répertoire installé, le [test de reprise](../../../deploy/conversation/rehearse_learning.py) s’exécute avec `PYTHONPATH=app:hermes:deps python3 -BS app/rehearse_learning.py` sur un profil temporaire. Deux processus ont reproduit la même empreinte et rejeté un faux contrôle. Le retrait et la relecture des 16 tours achevés ont aussi été testés sur une sauvegarde. Un tour historique reste indéterminé sans réémission.
- [Requalification M05](learning.json) après changement du code. Les deux propositions Qwen diffèrent par l’ordre des rubriques. Chacune a subi ses propres contrôles. Sur le service actif le bilan a pris 22 ms et son empreinte a été confirmée sur le Mac. Reproduire les deux réponses via `python3 -BS evidence/oracle/conversation-2026-12-23/ops/verify_workshop.py`. Pour reproduire la preuve V1 antérieure, utiliser la révision e313c26.
- [Observation](ops/observe.py) installée sur la minuterie existante toutes les quinze minutes. Depuis 12 h 42 UTC, les journaux comprennent aussi version, identité des processus, temps monotone, disque, limites, compteurs de tours et d’essais. La lecture se limite aux agrégats. Les relevés ne certifient ni la continuité ni la réussite de missions sur 30 jours.

L’utilisateur fournit les exemples et les valeurs de contrôle. Leur justesse métier et la validité en dehors des exemples restent à établir. Le mécanisme apprend des fonctions de deux variables dans une famille fixe. L’évolution du code applicatif, le transfert général entre domaines et l’entraînement de Qwen restent ouverts. La recette privée conserve son échéance et ses droits. Les exigences de la [recette M06](../../../docs/oracle/m06/RECETTE.md), dont l’évaluation indépendante, la campagne d’endurance et le pilotage physique Safari, restent à satisfaire.
