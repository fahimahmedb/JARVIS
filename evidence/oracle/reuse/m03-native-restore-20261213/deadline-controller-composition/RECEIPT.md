# M03 — composition de l'échéance mission avec la garde native DEV (14/12/2026)

Entrée nouvelle : M01 #7700944389, calcul cumulatif sur 107 GET séquentiels, non mesure native. Réemploi de M04 #7679595868 (échéance mission pendant projection avec admission simulée), du candidat DEV M04 290d581536571460c3fda6827e17f4a77e2dba36 (#7699245197), et du contrat M03 strict_bound_read. Aucun rejeu de ces bancs. R4 hôte gelé par OWNER et #7697932440.

## Question discriminante
Une vérification d'échéance effectuée uniquement avant l'observation d'autorité peut-elle laisser créer un contexte documentaire alors que son budget mission est déjà expiré ? Il ne s'agit pas d'une modification du code M04 existant, mais de la composition de son callback d'autorité par M03.

## Preuves directes
Sources complètes rehashées avant exécution :
- native_bound_read_guard_v2_dev.py 12f113cfd7aa3d6e563eb3f501aa8be093c040c9 à 758cf504accd71c450b781010782cdd9162e030d.
- jarvis/m04_controller.py 0ba9a83d3bdc655f5b3603d786f6dd0321d448a6 à 290d581536571460c3fda6827e17f4a77e2dba36.
- Test exact 4193008be580a0de1e4077056c84a867c91aaca3 ; journal exact 89b1bc429aaa1e74293c1133d57129a7d2cd05b9 ; rehash local et distant concordants.

Appel container.exec de ce tour : Python 3.13.5, SQLite 3.46.1, PID407, exit 0. SQLite locale sur disque, schéma minimal des colonnes consommées, véritables lectures RO du guard, identités/process_alive/STOP/réconciliation/reçu simulés, délai volontaire dans le callback reçu et horloge monotone réelle. Modules transport/reader/projection/DocumentGrant/Refusal = doubles explicites, aucun GET ni effet réel. Une observation adverse : précontrôle temporel seul construit le double transport après échéance. Deux contrôles : postcontrôle refuse avant construction ; contexte déjà ouvert, appel nominal puis garde lente dépassant échéance, second callback n'atteint pas le double projection, latch sticky (aucun nouvel appel d'autorité), fermeture maintenue. Base inchangée octet pour octet, pas de sidecar. Scratch DB supprimé par TemporaryDirectory et scratch de test supprimé après publication des deux blobs ; appel container.exec distinct PASS_OWN_SCRATCH_REMOVED.

## Raccord retenu (REUSE/CONNECT, aucune modification produit)
Au point de composition M03 déjà prévu, figer une seule échéance monotone par admission de mission ; même contexte guarded_document_controller pendant toute la mission. Le prédicat doit vérifier le temps après l'observation d'autorité. Précontrôle également utile pour éviter une vérification inutile si déjà expirée :
```python
def is_running():
    return (time.monotonic() < mission_deadline
            and admitted() is True
            and time.monotonic() < mission_deadline)
```
admitted désigne le contrôleur réellement autorisé, avec STOP et réconciliation réels, pas les callbacks de la fixture. La variable deadline du test est réassignée entre contextes distincts, jamais durant un contexte ; ce test ne prouve pas l'immutabilité d'un contrat runtime. Ne pas réarmer l'échéance ou reconstruire le contexte pour gagner budget. Le budget interne GET, le délai mission et le cleanup restent distincts. Aucune valeur 600 s admise par ce test : les durées sont des fixtures, le calcul M01 reste théorique. Le postcontrôle n'est ni préemption d'un callback bloqué, ni garantie atomique d'autorité, ni preuve de cessation OS/STOP distribué, ni mesure de latence native. Gardes et enveloppes réelles inchangées.

Reproduction : copier dans scratch privé les deux blobs exacts aux chemins ci-dessus, jarvis/__init__.py vide et test_deadline_composition.py à la racine ; python -I -B test_deadline_composition.py. Aucun besoin de projet, secret, accès hôte ou modèle. Ne pas rejouer sans contradiction nouvelle.

R4 NON_EXECUTED, T04/T03 réels restent non admis. Aucun nouveau contrôle requis M05 ; aucun changement de main/ETAT, droits, seuils, R4, code M04 ou coût. Revue indépendante non réalisée. Prochaine action : réutiliser cette composition dans le contrôleur indépendant lors du raccord réel admis, mesurer alors les phases monotones de M01 ; sinon PARK sans nouvelle fixture redondante.
